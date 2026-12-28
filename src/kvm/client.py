"""Client for the NanoKVM native MCP endpoint (app >= 2.5.0): POST /api/mcp, stateless JSON-RPC.

All coordinates in this module are screen pixels of the last screenshot; the device wants 0..1.
"""
import base64, io, itertools, os, time
import httpx
from PIL import Image

_ids = itertools.count(1)
SETTLE = .1  # Windows shows an input at most 72 ms (pointer, lock screen) after the KVM confirms it


class KVM:
    def __init__(self, url=None, key=None, timeout=30.0):
        self.url = (url or os.environ.get("KVM_URL", "http://127.0.0.1:8765")).rstrip("/") + "/api/mcp"
        key = key or os.environ.get("KVM_KEY", "")
        headers = {"Accept": "application/json, text/event-stream"}
        if key:
            headers["Authorization"] = f"Bearer {key}"
        self.http = httpx.Client(timeout=timeout, verify=False, headers=headers)
        self.size = (1920, 1080)  # updated by every screenshot
        self.last = None
        from kvm.live import configured
        self.live = configured(self.url)
        self.after = 0

    def call(self, tool, **args):
        body = {"jsonrpc": "2.0", "id": next(_ids), "method": "tools/call",
                "params": {"name": tool, "arguments": {k: v for k, v in args.items() if v is not None}}}
        # Wheel input over the web UI socket (kvm.live) makes the device refuse MCP input for ~3 s.
        # A refused call did nothing, so retrying it cannot double an action.
        give_up = time.monotonic() + 5
        while True:
            r = self.http.post(self.url, json=body)
            r.raise_for_status()
            msg = r.json()
            if "error" in msg:
                raise RuntimeError(f"{tool}: {msg['error']}")
            res = msg["result"]
            text = res["content"][0].get("text") if res.get("isError") else None
            if text and "manual control is active" in text and time.monotonic() < give_up:
                time.sleep(0.25)
                continue
            if text is not None:
                raise RuntimeError(f"{tool}: {text}")
            break
        if tool != "cube_screenshot":
            self.after = time.monotonic()+SETTLE
        return res

    # --- screen ---
    def screenshot(self, quality=None) -> Image.Image:
        if self.live and quality is None:
            got = self.live.get(self.after)
            if not got:  # never fall back to still(): it would show an old screen
                raise RuntimeError("no live picture: " + (self.live.error or "no HDMI signal, the PC's display is "
                                   "probably asleep. Wake it with ShiftLeft, then read again"))
            img=got[1].to_image()
            self.size,self.last=img.size,img
            return img
        return self.still(quality)

    def still(self, quality=None):
        # The KVM's JPEG encoder keeps two finished pictures from whenever it last ran, even 30 minutes ago.
        for _ in range(3):
            res = self.call("cube_screenshot", quality=quality)
        data = next(c["data"] for c in res["content"] if c["type"] == "image")
        img = Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")
        self.size, self.last = img.size, img
        return img

    # --- mouse (pixels) ---
    def _norm(self, x, y):
        w, h = self.size
        return min(max(x / w, 0), 1), min(max(y / h, 0), 1)

    def move(self, x, y):
        nx, ny = self._norm(x, y)
        self.call("cube_move_mouse", mode="absolute", x=nx, y=ny)

    def click(self, x, y, button="left", clicks=1):
        nx, ny = self._norm(x, y)
        self.call("cube_click_mouse", mode="absolute", button=button, clicks=clicks, x=nx, y=ny)

    def scroll(self, notches):
        """notches > 0 scrolls DOWN (we flip to HID convention, where +wheel is up)."""
        self.call("cube_scroll_mouse", deltaY=-int(notches))

    # --- keyboard ---
    def type(self, text, language, reading=None):
        from kvm.typing_ime import type_text
        try:
            return type_text(self.live, text, language, reading)
        finally:
            self.after = time.monotonic()+SETTLE

    def keys(self, *codes, hold_ms=None):
        """KeyboardEvent.code names, e.g. keys('ControlLeft', 'KeyL')."""
        return self.call("cube_press_keys", keys=list(codes), holdMs=hold_ms)

    def settle(self, s=0.4):
        time.sleep(s)
