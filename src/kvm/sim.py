"""Simulated NanoKVM Lite: speaks the device's native MCP protocol (cube_* tools, app 2.5.x),
but the "target machine" is a headless Chromium page at the LG EDID mode (1920x1080).

Realism knobs (env): SIM_JPEG_Q (device clamps to 51-60), SIM_SHOT_MS / SIM_HID_MS (added latency).
Test-only endpoints: POST /sim/load {"url"}, GET /sim/clicks, GET /sim/boxes.
Never touches the host machine's real input or display.
"""
import base64, io, json, os, sys, threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer
from playwright.sync_api import sync_playwright
from PIL import Image, ImageDraw

W, H = 1920, 1080
Q = max(51, min(60, int(os.environ.get("SIM_JPEG_Q", 55))))
SHOT_MS = int(os.environ.get("SIM_SHOT_MS", 120))
HID_MS = int(os.environ.get("SIM_HID_MS", 15))

# Recorded in-page: every real mouse event's target. Lets the bench check where a click landed.
INIT_JS = """
window.__clicks = [];
addEventListener('mousedown', e => {
  const t = e.target.closest('[data-t]');
  window.__clicks.push({x: e.clientX, y: e.clientY, t: t ? t.dataset.t : null, b: e.button});
}, true);
"""
BOXES_JS = """[...document.querySelectorAll('[data-t]')].map(e => {
  const r = e.getBoundingClientRect(); return {t: e.dataset.t, x: r.x, y: r.y, w: r.width, h: r.height};
})"""
MODS = {"ControlLeft": "Control", "ControlRight": "Control", "ShiftLeft": "Shift", "ShiftRight": "Shift",
        "AltLeft": "Alt", "AltRight": "Alt", "MetaLeft": "Meta", "MetaRight": "Meta"}


class Device:
    """All Playwright calls run on one thread (Playwright sync API is not thread-safe)."""

    def __init__(self, url):
        self.lock = threading.Lock()
        self.pw = sync_playwright().start()
        self.browser = self.pw.chromium.launch(headless=True)
        self.page = self.browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
        self.page.add_init_script(INIT_JS)
        self.cursor = (W // 2, H // 2)
        self.load(url)

    def load(self, url):
        self.page.goto(url)
        self.page.wait_for_load_state("networkidle")
        self.page.evaluate("document.fonts.ready")

    def screenshot(self):
        png = self.page.screenshot(type="png")
        img = Image.open(io.BytesIO(png)).convert("RGB")
        x, y = self.cursor  # HDMI capture includes the OS pointer
        d = ImageDraw.Draw(img)
        d.polygon([(x, y), (x, y + 17), (x + 4, y + 13), (x + 7, y + 20), (x + 9, y + 19), (x + 6, y + 12), (x + 12, y + 12)],
                  fill="white", outline="black")
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=Q)
        time.sleep(SHOT_MS / 1000)
        return buf.getvalue()

    def tool(self, name, a):
        m = self.page.mouse
        if name == "cube_screenshot":
            return [{"type": "image", "data": base64.b64encode(self.screenshot()).decode(), "mimeType": "image/jpeg"}]
        time.sleep(HID_MS / 1000)
        if name in ("cube_move_mouse", "cube_click_mouse"):
            if a.get("mode", "absolute") == "absolute" and "x" in a:
                self.cursor = (int(a["x"] * W), int(a["y"] * H))
            elif "deltaX" in a or "deltaY" in a:
                self.cursor = (self.cursor[0] + a.get("deltaX", 0), self.cursor[1] + a.get("deltaY", 0))
            m.move(*self.cursor)
            if name == "cube_click_mouse":
                m.click(*self.cursor, button=a.get("button", "left"), click_count=a.get("clicks", 1))
        elif name == "cube_scroll_mouse":
            m.move(*self.cursor)
            m.wheel(0, -a["deltaY"] * 100)  # HID +wheel = up; ~100px per notch like Chrome/Windows
            time.sleep(0.15)
        elif name == "cube_type_text":
            self.page.keyboard.type(a["text"], delay=a.get("delayMs", 30) or 0)
        elif name == "cube_press_keys":
            keys = [MODS.get(k, k) for k in a["keys"]]
            self.page.keyboard.press("+".join(keys))
        else:
            raise ValueError(f"unknown tool {name}")
        return [{"type": "text", "text": '{"ok":true}'}]


TOOLS = ["cube_type_text", "cube_press_keys", "cube_move_mouse", "cube_click_mouse", "cube_scroll_mouse", "cube_screenshot"]


def serve(url, port=8765, key=""):
    dev = Device(url)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def reply(self, obj, code=200):
            b = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            with dev.lock:
                if self.path == "/sim/clicks":
                    return self.reply(dev.page.evaluate("window.__clicks"))
                if self.path == "/sim/boxes":
                    return self.reply(dev.page.evaluate(BOXES_JS))
            self.reply({"error": "not found"}, 404)

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
            if self.path == "/sim/load":
                with dev.lock:
                    dev.load(body["url"])
                    dev.cursor = (W // 2, H // 2)
                return self.reply({"ok": True})
            if self.path != "/api/mcp":
                return self.reply({"error": "not found"}, 404)
            if key and self.headers.get("Authorization") != f"Bearer {key}":
                return self.reply({"error": "unauthorized"}, 401)
            rid, method = body.get("id"), body.get("method")
            if method == "initialize":
                return self.reply({"jsonrpc": "2.0", "id": rid, "result": {
                    "protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
                    "serverInfo": {"name": "nanokvm-cube-remote-control (sim)", "version": "v1.0.0"}}})
            if method == "tools/list":
                return self.reply({"jsonrpc": "2.0", "id": rid, "result": {"tools": [{"name": t} for t in TOOLS]}})
            if method == "tools/call":
                p = body["params"]
                try:
                    with dev.lock:
                        content = dev.tool(p["name"], p.get("arguments", {}))
                    return self.reply({"jsonrpc": "2.0", "id": rid, "result": {"content": content}})
                except Exception as e:
                    return self.reply({"jsonrpc": "2.0", "id": rid, "result": {"isError": True, "content": [{"type": "text", "text": str(e)}]}})
            self.reply({"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": method}})

    srv = HTTPServer(("127.0.0.1", port), Handler)  # single-threaded on purpose: Playwright objects are thread-bound
    print(f"sim NanoKVM on http://127.0.0.1:{port} showing {url}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    serve(sys.argv[1] if len(sys.argv) > 1 else "about:blank", int(sys.argv[2]) if len(sys.argv) > 2 else 8765)
