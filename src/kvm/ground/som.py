"""Set-of-Marks: number the elements.py candidates on the screenshot, ask the model for the number.

Env knobs (read per call):
  SOM_STYLE = outline (box + number tag, default) | badge (number tag only, beside the element)
  SOM_VIEW  = auto (default: full if <= cap marks, halves if <= 2.5x cap, else quads) | full (one 1280-wide downscale)
              | halves / quads (native-res tiles, all sent in the same single call)
  SOM_LIST  = 1: also list each tag's OCR text + position in the prompt (OmniParser's "local semantics")
  SOM_CAP   = max marks per image (default 120); over it, keep text first, then icon-sized boxes (see _rank)
"""
import os
from PIL import ImageDraw, ImageFont
from kvm.ground.elements import selection_id, candidates, frac_in

COLORS = ["#e6194b", "#3cb44b", "#4363d8", "#f58231", "#911eb4", "#008080", "#9a6324", "#800000", "#000075", "#f032e6"]


def _overlaps(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def draw(img, marks, style, font_px=13):
    """marks: [(num, (x,y,w,h))] in img pixels. Tags go outside the box, greedily placed to avoid other tags."""
    img = img.copy()
    d = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=font_px)
    boxes = [(x - 1, y - 1, x + w + 1, y + h + 1) for _, (x, y, w, h) in marks]
    placed = []
    for k, (num, (x, y, w, h)) in enumerate(marks):
        col = COLORS[k % len(COLORS)]
        if style == "outline":
            d.rectangle((x - 1, y - 1, x + w, y + h), outline=col, width=1)
        tw = d.textlength(str(num), font=font) + 4
        th = font_px + 2
        spots = [(x - tw, y - th / 2 + h / 2), (x, y - th), (x + w, y - th / 2 + h / 2), (x, y + h), (x - tw, y - th),
                 (x + w - tw, y - th), (x + w - tw, y + h), (x + w, y - th), (x - tw, y + h)]
        others = placed + boxes[:k] + boxes[k + 1:]
        free = [(sx, sy, sx + tw, sy + th) for sx, sy in spots if sx >= 0 and sy >= 0 and sx + tw <= img.width and sy + th <= img.height]
        fx, fy = max(0, min(x, img.width - tw)), max(0, min(y, img.height - th))
        r = next((r for r in free if not any(_overlaps(r, p) for p in others)),  # clear of every element and tag
                 next((r for r in free if not any(_overlaps(r, p) for p in placed)), (fx, fy, fx + tw, fy + th)))  # else clear of tags
        placed.append(r)
        d.rectangle(r, fill=col)
        d.text((r[0] + 2, r[1]), str(num), fill="white", font=font)
    return img


def _rank(c, texts):
    """Keep order under the cap: text, icon-like boxes clear of text, other boxes, boxes touching text (glyph debris)."""
    if c["text"]:
        return 0, len(c["text"])
    x, y, w, h = c["box"]
    if any(frac_in(c["box"], t) > 0 for t in texts):
        return 3, 0
    return (1 if 8 <= w <= 64 and 8 <= h <= 64 and max(w / h, h / w) <= 3 else 2), w * h


def _cap(cands, cap):
    if len(cands) <= cap:
        return cands
    texts = [c["box"] for c in cands if c["text"]]
    keep = sorted(range(len(cands)), key=lambda i: _rank(cands[i], texts))[:cap]
    return [cands[i] for i in sorted(keep)]


def locate(img, instruction, ctx):
    style, view, cap = os.environ.get("SOM_STYLE", "outline"), os.environ.get("SOM_VIEW", "auto"), int(os.environ.get("SOM_CAP", 120))
    W, H = img.size
    cands = candidates(img)
    if view == "auto":  # one downscaled image while marks stay readable, else native-res halves, else quadrants
        view = "full" if len(cands) <= cap else "halves" if len(cands) <= 2.5 * cap else "quads"
    if view == "full":
        s = 1280 / W
        marks = [(i, c["box"]) for i, c in enumerate(_cap(cands, cap))]
        images = [draw(img.resize((1280, round(H * s))), [(i, tuple(round(v * s) for v in b)) for i, b in marks], style)]
        where = "This is a screenshot."
    else:  # native-res tiles, one call: small icons and their tags stay legible
        xs = (0, W // 2, W)
        ys = (0, H) if view == "halves" else (0, H // 2, H)
        tiles = [(x, y, right - x, bottom - y) for y, bottom in zip(ys, ys[1:])
                 for x, right in zip(xs, xs[1:]) if right > x and bottom > y]
        images, marks = [], []
        for tx, ty, tw, th in tiles:
            cs = _cap([c for c in cands if tx <= c["box"][0] + c["box"][2] / 2 < tx + tw and ty <= c["box"][1] + c["box"][3] / 2 < ty + th], cap)
            m = [(len(marks) + i, c["box"]) for i, c in enumerate(cs)]
            marks += m
            images.append(draw(img.crop((tx, ty, tx + tw, ty + th)), [(i, (x - tx, y - ty, w, h)) for i, (x, y, w, h) in m], style, 15))
        where = ("The two images are the left and right halves of one screen." if view == "halves" else
                 "The four images are the top-left, top-right, bottom-left and bottom-right quarters of one screen.")
    ctx._som_images = images  # for debugging
    if not marks:
        return {"x": None, "n_marks": 0, "view": view}
    look = "a numbered tag in its outline's colour" if style == "outline" else "a small numbered tag"
    listing = ""
    if os.environ.get("SOM_LIST") == "1":  # OmniParser-style local semantics: each tag's OCR text and position
        text_of = {c["box"]: c["text"] for c in cands}
        listing = "Tags (OCR text or [non-text], center x,y in full-screen pixels):\n" + "\n".join(
            f'{i} {repr(text_of[b]) if text_of[b] else "[non-text]"} ({b[0] + b[2] // 2},{b[1] + b[3] // 2})' for i, b in marks) + "\n"
    txt = ctx.ask(f"{where} Candidate UI elements each carry {look}, placed just outside the element "
                  f"(usually to its left or above).\n{listing}Target: {instruction}\n"
                  "Reply with only the tag number of the target, or `none` if the target has no tag.", images)
    idx = selection_id(txt, len(marks))
    if idx is None:
        return {"x": None, "raw": txt, "n_marks": len(marks), "view": view}
    x, y, w, h = marks[idx][1]
    return {"x": x + w // 2, "y": y + h // 2, "raw": txt, "n_marks": len(marks), "view": view}
