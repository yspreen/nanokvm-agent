"""Shared helpers for the narrowing strategies (quadrant, grid, tiles, cursor).

Boxes are (x0, y0, x1, y1) in screen pixels. Variants come from env KVM_VARIANT="key=val,key=val".
"""
import os, re, threading
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw, ImageFont
from kvm import llm

_lock = threading.Lock()


def variant(**defaults):
    """Defaults overridden by KVM_VARIANT; values are cast to the default's type."""
    for kv in os.environ.get("KVM_VARIANT", "").split(","):
        k, _, v = kv.partition("=")
        if k in defaults:
            defaults[k] = type(defaults[k])(v)
    return defaults


def ask(ctx, prompt, images):
    """ctx.ask, but thread-safe accounting (Ctx's counters are plain +=)."""
    text, dt = llm.ask(prompt, images, model=ctx.model)
    with _lock:
        ctx.calls += 1
        ctx.llm_s += dt
    return text


def par(ctx, jobs):
    """jobs: [(prompt, [images])] -> [text], all in parallel."""
    with ThreadPoolExecutor(len(jobs)) as ex:
        return list(ex.map(lambda j: ask(ctx, *j), jobs))


def xy(txt):
    m = re.search(r"(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)", txt)
    return (float(m[1]), float(m[2])) if m else None


def num(txt, default=None):
    """Last number in txt (models sometimes reason first and answer last)."""
    m = re.findall(r"\d+", txt)
    return int(m[-1]) if m else default


def yes(txt):
    m = re.findall(r"\b(yes|no)\b", txt.lower())
    return bool(m) and m[-1] == "yes"


def clamp(box, w, h):
    x0, y0, x1, y1 = box
    return max(0, round(x0)), max(0, round(y0)), min(w, round(x1)), min(h, round(y1))


def grow(box, m, w, h):
    """Expand a box by m (fraction of its size) on every side."""
    x0, y0, x1, y1 = box
    dx, dy = (x1 - x0) * m, (y1 - y0) * m
    return clamp((x0 - dx, y0 - dy, x1 + dx, y1 + dy), w, h)


def view(img, box, long=1024):
    """Crop box and rescale so the long side is `long` px. Returns (image, scale)."""
    c = img.crop(box)
    s = long / max(c.size)
    return c.resize((round(c.width * s), round(c.height * s))), s


def center(box):
    return {"x": round((box[0] + box[2]) / 2), "y": round((box[1] + box[3]) / 2)}


def font(size):
    try:
        return ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", size)
    except OSError:
        return ImageFont.load_default(size)


def label(d, xy_, text, size):
    """Readable label: white text on a dark translucent-looking box."""
    f = font(size)
    l, t, r, b = d.textbbox(xy_, text, font=f)
    d.rectangle((l - 3, t - 2, r + 3, b + 2), fill=(20, 20, 20))
    d.text(xy_, text, fill=(255, 255, 0), font=f)


def point(ctx, img, box, instruction, long=1024):
    """One coordinate call inside box -> screen (x, y) or None."""
    v, s = view(img, box, long)
    txt = ask(ctx, f"The image is {v.width}x{v.height} pixels. Find: {instruction}.\n"
                   "Reply with only the pixel coordinates of its center as `x,y`, or `none` if it is not visible.", [v])
    p = xy(txt)
    if not p or not (0 <= p[0] < v.width and 0 <= p[1] < v.height):
        return None
    return tuple(min(end - 1, round(start + val * (end - start) / size))
                 for start, end, val, size in zip(box, box[2:], p, v.size))


def blend_lines(img, lines, color=(255, 0, 255), alpha=150, width=2):
    """Draw semi-transparent lines [(x0,y0,x1,y1)] onto an RGB image, return new image."""
    over, o = img.convert("RGBA"), Image.new("RGBA", img.size)
    layer = ImageDraw.Draw(o)
    for ln in lines:
        layer.line(ln, fill=(*color, alpha), width=width)
    over.alpha_composite(o)
    return over.convert("RGB")
