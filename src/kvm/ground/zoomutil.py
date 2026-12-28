"""Shared helpers for the coordinate-predicting strategies: crop a box of the screenshot, resize it for the
model, ask for a point, map the answer back to screen pixels. Boxes are (x0, y0, x1, y1) in screen pixels."""
import re
from concurrent.futures import ThreadPoolExecutor
from PIL import Image

PROMPTS = {
    "px": "The image is {w}x{h} pixels. Find: {q}.\nReply with only the pixel coordinates of its center as `x,y`, or `none` if it is not visible.",
    "norm": "Find: {q}.\nReply with only the coordinates of its center, normalized to 0-1000 on both axes (0,0 top-left, 1000,1000 bottom-right), as `x,y`, or `none` if it is not visible.",
    "bbox": "The image is {w}x{h} pixels. Find: {q}.\nReply with only its bounding box in pixels as `x1,y1,x2,y2`, or `none` if it is not visible.",
}
CROP_NOTE = "This is a zoomed-in part of a larger screenshot. "


def fit_box(cx, cy, w, h, W, H):
    """w x h box centred on (cx, cy), shifted back inside the W x H image (never larger than it)."""
    w, h = min(max(1, round(w)), W), min(max(1, round(h)), H)
    x0, y0 = min(max(cx - w / 2, 0), W - w), min(max(cy - h / 2, 0), H - h)
    x0, y0 = round(x0), round(y0)
    return x0, y0, x0 + w, y0 + h


def ask_point(ctx, img, q, box=None, width=1280, fmt="px", **kw):
    """Show `box` of img (default: all of it) resized to `width` px wide, ask where q is.
    Returns (x, y) in img pixels, or None if the model says it is not there."""
    full = (0, 0, *img.size)
    box = box or full
    view = img.crop(box)
    w, h = view.size
    s = width / w
    if s != 1:
        view = view.resize((width, max(1, round(h * s))), Image.LANCZOS)
    note = CROP_NOTE if tuple(box) != full else ""
    txt = ctx.ask(note + PROMPTS[fmt].format(w=view.width, h=view.height, q=q), [view], **kw)
    # the reply may reason first ("INV-4477 is the paid one... 1784,639"): take the LAST number tuple
    k = 4 if fmt == "bbox" else 2
    pair = r"\s*,\s*".join([r"(\d+(?:\.\d+)?)"] * k)
    m = re.search(r"(?<![\w.,+\-])" + pair + r"[\s\])`*.]*$", txt)
    if not m:
        return None
    n = [float(v) for v in m.groups()]
    if re.search(r"[,+-]\s*$", txt[:m.start()]):
        return None
    if fmt == "bbox" and not (n[0] < n[2] <= view.width and n[1] < n[3] <= view.height):
        return None
    x, y = ((n[0] + n[2]) / 2, (n[1] + n[3]) / 2) if fmt == "bbox" else n[:2]
    if fmt == "norm":
        if max(x, y) > 1000:
            return None
        return box[0] + x * (w - 1) / 1000, box[1] + y * (h - 1) / 1000
    if x >= view.width or y >= view.height:
        return None
    return box[0] + min(w - 1, x * w / view.width), box[1] + min(h - 1, y * h / view.height)


def pmap(f, items):
    """Run f over items in parallel threads (each model call is a ~2 s subprocess, so threads are enough)."""
    items = list(items)
    with ThreadPoolExecutor(len(items)) as ex:
        return list(ex.map(f, items))


def result(p, **debug):
    return {"x": None, **debug} if p is None else {"x": round(p[0]), "y": round(p[1]), **debug}
