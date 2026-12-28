import io, json, shutil
from pathlib import Path
from PIL import Image
from kvm.sim import *
from kvm.document import capture


class Browser:
    synthetic = True

    def __init__(self, d):
        self.d = d
        self.positions = []

    def move(self, x, y):
        self.d.cursor = (x, y)

    def screenshot(self):
        img = Image.open(io.BytesIO(self.d.screenshot())).convert("RGB")
        self.positions.append(self.d.page.eval_on_selector("#s", "e=>e.scrollTop"))
        return img

    def scroll(self, n):
        self.d.tool("cube_scroll_mouse", {"deltaY": -n})


if __name__ == "__main__":
    d = Device("about:blank")
    try:
        for name, rect in [
            ("doc", (300, 140, 884, 720)),
            ("log", (100, 180, 1284, 640)),
            ("settings", (520, 196, 864, 724)),
        ]:
            d.load(
                (Path(__file__).parent / "scenes" / f"ocr_scroll_{name}.html")
                .resolve()
                .as_uri()
            )
            k = Browser(d)
            expected = rect[3] + d.page.eval_on_selector(
                "#s", "e=>e.scrollHeight-e.clientHeight"
            )
            result = capture(
                k,
                rect,
                max_scrolls=100,
                end_text="End of document. Thank you for reading."
                if name == "doc"
                else "",
            )
            print(
                name,
                result["status"],
                expected,
                result["height"],
                result["reason"],
                result["capture_seconds"],
                k.positions,
                flush=True,
            )
            assert result["height"] == expected and result["reason"] == "motion stopped"
            shutil.rmtree(result["directory"])
    finally:
        d.browser.close()
        d.pw.stop()
