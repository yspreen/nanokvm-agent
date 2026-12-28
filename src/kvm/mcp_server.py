"""MCP server for agents (T3 / Claude Code / Codex): drive a NanoKVM over Tailscale.

Wraps the device's own MCP (/api/mcp) and adds what an agent needs on top: downscaled screenshots
with an explicit coordinate mapping, zoomed crops, fast OCR, scroll-and-read and click-by-description.
All coordinates the tools take and return are SCREEN pixels (the target's resolution, 1920x1080 on our EDID).
Env: KVM_URL, KVM_KEY, KVM_STRATEGY (default guarded), KVM_MODEL (default sonnet).
"""
import functools, io, json, logging, os
import anyio, httpx
from mcp.server.mcpserver import MCPServer, Image
from mcp.server.mcpserver.exceptions import ToolError
from typing import Literal
from kvm.client import KVM

logging.getLogger("httpx").setLevel(logging.WARNING)
mcp = MCPServer("kvm")
_k = None


def kvm():
    global _k
    _k = _k or KVM()
    return _k


_turn = anyio.Lock()  # first come, first served


def tool(fn):
    """Register a tool. Calls run one at a time in the order they arrive, so a read never overtakes the input
    before it, and the agent sees why a call failed."""
    @functools.wraps(fn)
    async def run(*args, **kw):
        async with _turn:
            try:
                return await anyio.to_thread.run_sync(functools.partial(fn, *args, **kw))
            except (ValueError, RuntimeError, httpx.HTTPError) as exc:
                raise ToolError(str(exc) or type(exc).__name__) from exc
    mcp.tool()(run)
    return fn


def _jpeg(img):
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90, subsampling=0)
    return Image(data=buf.getvalue(), format="jpeg")


@tool
def screenshot(width: int = 1280) -> list:
    """See the remote screen. Returns an image downscaled to `width` and the factor to convert image
    pixels back to screen pixels (multiply). Use zoom() to look closely at small things."""
    img = kvm().screenshot()
    f = img.width / width
    small = img.resize((width, round(img.height / f)), 2)  # bilinear, half the time of bicubic
    return [_jpeg(small), f"screen {img.width}x{img.height}; image {small.width}x{small.height}; "
                         f"screen_px = image_px * {f:.4f}"]


@tool
def zoom(x: int, y: int, w: int, h: int, scale: float = 2.0) -> list:
    """Native-resolution crop of the screen region (x,y,w,h in screen px), upscaled by `scale`.
    A point at crop pixel (cx,cy) is screen (x + cx/scale, y + cy/scale)."""
    img = kvm().screenshot().crop((x, y, x + w, y + h))
    return [_jpeg(img.resize((round(w * scale), round(h * scale)))), f"origin ({x},{y}), scale {scale}"]


@tool
def ocr(x: int = 0, y: int = 0, w: int = 0, h: int = 0, fast: bool = False) -> str:
    """Read text on screen (whole screen if w/h are 0). One line per text box: `x,y wxh  text` (screen px).
    Cheaper and more exact than looking at a screenshot when you need the words."""
    from kvm.ocr import ocr as run
    lines = run(kvm().screenshot(), (x, y, w, h) if w and h else None, level="fast" if fast else "accurate")
    return "\n".join(f"{l['box'][0]},{l['box'][1]} {l['box'][2]}x{l['box'][3]}  {l['text']}" for l in lines) or "(no text)"


@tool
def click(x: int, y: int, button: str = "left", double: bool = False) -> str:
    """Click at screen pixel (x, y). button: left | right."""
    kvm().click(x, y, button=button, clicks=2 if double else 1)
    return "ok"


@tool
def move(x: int, y: int) -> str:
    """Move the pointer to screen pixel (x, y) (hover)."""
    kvm().move(x, y)
    return "ok"


@tool
def scroll(notches: int, x: int = -1, y: int = -1) -> str:
    """Scroll the wheel; positive = down. Moves the pointer to (x, y) first if given, so the right pane scrolls."""
    if x >= 0 and y >= 0:
        kvm().move(x, y)
    kvm().scroll(notches)
    return "ok"


@tool
def scroll_frame(notches: int, x: int=0, y: int=0, w: int=0, h: int=0) -> list:
    """Scroll once and return first visibly changed frame, optionally cropped. Region is observation only. Never retry on timeout."""
    from kvm.live import scroll_frame as run
    image,changed,ms=run(kvm(),notches,(x,y,w,h) if w or h else None)
    return [_jpeg(image),f"changed={changed} elapsed_ms={ms} origin={x},{y}; motion may still be in progress"]

@tool
def run_script(script: str, region: list[int] | None=None, output: str="images",
               end_text: str="", dry_run: bool=False) -> str:
    """Run a bounded KVM recipe. Separate actions by newline or semicolon. Example double click 400 500; capture all; hit alt f4; hit down; repeat 3x. Provide centered [x,y,w,h] for capture. Without end_text, stationary probes allow continuation without proving completeness. Dry run parses only."""
    from kvm.script import run
    return json.dumps(run(kvm(),script,region,output,end_text,dry_run))


@tool
def scroll_document(x: int, y: int, w: int, h: int, max_scrolls: int=200,
                    max_seconds: float=120, output: str="images", end_text: str="", from_top: bool=False) -> str:
    """Capture a whole scrolling pane as verified stitched tiles and return a JSON manifest.
    from_top=True first scrolls to the beginning, so one call captures everything. The pointer is parked
    at the rectangle's center, so pick a content-only rectangle inside the pane, excluding fixed chrome.
    Outputs: images, both, text, contact_sheet. Optional end_text is an exact final line.
    reason "motion stopped" means the end was reached; anything else is a fail-closed stop. Never retry blindly."""
    from kvm.document import capture
    return json.dumps(capture(kvm(), (x,y,w,h), max_scrolls, max_seconds, output, end_text, top=from_top))


@tool
def read(x: int = 0, y: int = 0, w: int = 0, h: int = 0, max_scrolls: int = 20) -> str:
    """Scroll through a region (whole screen if w/h are 0) from where it is now to the end, OCR every page and
    return the stitched text without the overlap. For long documents, logs, settings lists."""
    from kvm.read import read as run
    res = run(kvm(), (x, y, w, h) if w and h else None, max_scrolls=max_scrolls)
    return res["text"] if isinstance(res, dict) else str(res)


@tool
def find(description: str) -> str:
    """Locate an element described in words ("the Delete button in the row for INV-4471"); returns `x,y` in
    screen px without clicking, or `not found`. Defaults to guarded visual agreement."""
    from kvm.ground import Ctx, get
    k = kvm()
    r = get(os.environ.get("KVM_STRATEGY", "guarded"))(k.screenshot(), description, Ctx(k, os.environ.get("KVM_MODEL", "sonnet")))
    return f"{r['x']},{r['y']}" if r.get("x") is not None else "not found"


@tool
def click_element(description: str, button: str = "left", double: bool = False) -> str:
    """Guarded by default. Never bypass a refusal with a guessed point. Returns the clicked `x,y` or `not found`. Take a screenshot afterwards to verify."""
    if os.getenv("KVM_STRATEGY", "guarded") == "guarded" and (double or button != "left"):
        return "refused: guarded mode permits one left click"
    xy = find(description)
    if xy != "not found":
        x, y = map(int, xy.split(","))
        click(x, y, button, double)
    return xy


@tool
def type_text(text: str, language: Literal["english", "japanese"], reading: str | None = None) -> list:
    """Verified Windows JIS mode. English printable ASCII or Japanese kana/kanji composition.
    Optional reading supplies the whole phrase in kana. Inspect conversion before accepting.
    Confirm focus and no pending composition first. Inspect after sending. Never blindly retry.
    """
    try:
        status = kvm().type(text, language, reading)
    except (ValueError, RuntimeError) as exc:
        return [f"stopped: {exc}. Inspect field for partial text before any further input."]
    return [status, _jpeg(kvm().screenshot())]


@tool
def press_keys(keys: list[str]) -> str:
    """Press one shortcut, KeyboardEvent.code names held together: ["ControlLeft","KeyC"], ["Enter"], ["MetaLeft","Space"]."""
    kvm().keys(*keys)
    return "ok"


def main():
    from kvm.ocr import warm
    warm()  # compile Vision 'accurate' in the background (cold cache = 30-60 s once per OS build)
    mcp.run()


if __name__ == "__main__":
    main()
