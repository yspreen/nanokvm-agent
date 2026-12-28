"""Training-free UI element candidates (UIED-style): OCR text boxes + OpenCV non-text boxes, merged and deduped.

Box format everywhere: (x, y, w, h) in screen pixels.
"""
import hashlib, re
import cv2
import numpy as np
from kvm.ocr import ocr

JUNK = re.compile(r"^[^\w\"'(]{1,2}\s+|^[a-z@©®_]\s+(?=[A-Z])")  # Vision reads icons as "•", "@", "©", "a " before labels
_cache = {}


def texts(img, level="accurate"):
    """OCR pieces, cached per screenshot (content hash: id()s get reused). Vision lines are cut into pieces at
    ink gaps (see _split); each piece keeps its line index in "line" so callers can re-join neighbours.
    text "" marks a piece that is an icon: a lone glyph, or a line Vision itself doubted (conf < 0.5)."""
    k = (img.size, img.mode, hashlib.md5(img.tobytes()).digest(), level)
    if k not in _cache:
        _cache.clear()
        bw = edges(img)
        _cache[k] = [{**p, "line": i} for i, l in enumerate(ocr(img, level=level)) for p in _split(bw, l)]
    return _cache[k]


def _split(bw, l):
    """Vision glues neighbours on one baseline into one line ("< > Downloads", menu-bar icons + clock, status-bar
    items, BIOS columns). Cut at ink-free gaps > 0.25x line height (word spaces mostly close up in the edge map)
    and hand each word to the piece under its estimated x (re-OCRing pieces cost seconds on BIOS screens).
    Pieces are cut finer than labels; callers that match label text re-join neighbours via "line"."""
    x, y, w, h = l["box"]
    text = JUNK.sub("", l["text"]).strip() if l["conf"] >= 0.5 else ""
    m = h // 5  # inset: Vision's line boxes often graze a bar's border, which would ink every column
    ink = np.flatnonzero(bw[max(y + m, 0):y + h - m, max(x, 0):x + w].any(axis=0))
    gaps = np.flatnonzero(np.diff(ink) > max(4, 0.25 * h)) if len(ink) else []
    pieces = [[int(a), int(b), []] for a, b in zip(np.r_[ink[0], ink[gaps + 1]], np.r_[ink[gaps], ink[-1]])] if len(gaps) else [[0, w - 1, []]]
    for t in re.finditer(r"\S+", text):
        c = w * (t.start() + t.end()) / 2 / len(text)
        min(pieces, key=lambda p: max(p[0] - c, c - p[1], 0))[2].append(t[0])
    out = []
    for a, b, ws in pieces:
        t = " ".join(ws)
        t = "" if len(t) == 1 else t  # a lone glyph ("=", "Q", "8") is how Vision reads an icon
        p = out[-1] if out else None
        if p and t and p["text"] and x + a - p["box"][0] - p["box"][2] <= 0.5 * h:  # monospace/BIOS word spaces
            p["text"], p["box"] = f'{p["text"]} {t}'.strip(), (p["box"][0], y, x + b + 1 - p["box"][0], h)
        else:
            out.append({"text": t, "conf": l["conf"], "box": (x + a, y, b - a + 1, h)})
    return out


def edges(img):
    """Binary edge map (morphological gradient above JPEG noise ~15, small gaps closed) with straight runs >= 50px
    erased: table grids, panel borders and long button outlines would otherwise glue cells together and shatter
    into hundreds of fragment boxes."""
    g = cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2GRAY)
    grad = cv2.morphologyEx(g, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
    _, bw = cv2.threshold(grad, 18, 255, cv2.THRESH_BINARY)
    bw = cv2.morphologyEx(bw, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    for k in ((50, 1), (1, 50)):
        bw = cv2.subtract(bw, cv2.morphologyEx(bw, cv2.MORPH_OPEN, np.ones(k, np.uint8)))
    return bw


def ui_boxes(img):
    """Non-text boxes: contours of the edge map (icons, toggles, checkboxes, small buttons)."""
    cs, _ = cv2.findContours(edges(img), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    out = []
    for c in cs:
        x, y, w, h = cv2.boundingRect(c)
        if 4 <= w <= 400 and 6 <= h <= 120 and w * h >= 40 and max(w / h, h / w) <= 6:
            out.append((x, y, w, h))
    return out


def iou(a, b):
    ix = max(0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
    i = ix * iy
    return i / (a[2] * a[3] + b[2] * b[3] - i or 1)


def inside(a, b, slack=4):
    """a lies within b."""
    return a[0] >= b[0] - slack and a[1] >= b[1] - slack and a[0] + a[2] <= b[0] + b[2] + slack and a[1] + a[3] <= b[1] + b[3] + slack


def frac_in(a, b):
    """Fraction of a's area inside b."""
    ix = max(0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
    return ix * iy / (a[2] * a[3] or 1)


def candidates(img, cap=None):
    """[{box, text}]: OCR pieces first (text None = icon), then non-text boxes that neither duplicate a kept box
    nor sit inside a text piece."""
    out = [{"box": l["box"], "text": l["text"] or None} for l in texts(img)]
    tb = [c["box"] for c in out]
    for b in sorted(ui_boxes(img), key=lambda b: b[2] * b[3]):  # small first: icons before their containers
        if any(iou(b, c["box"]) > 0.5 for c in out) or any(frac_in(b, t) > 0.6 for t in tb):
            continue
        if sum(inside(c["box"], b) for c in out) >= 3:  # containers of 3+ kept boxes are layout, not controls
            continue
        out.append({"box": b, "text": None})
    return out[:cap]


def center(b):
    return b[0] + b[2] / 2, b[1] + b[3] / 2


def recall(cands, targets):
    """targets: [{x,y,w,h}] from /sim/boxes. Returns (hit, cover): hit = some candidate's center lies in the target
    (clicking that mark would land); cover = some candidate no larger than 4x the target covers the target's center."""
    hit = cover = 0
    for t in targets:
        tb = (t["x"], t["y"], t["w"], t["h"])
        cx, cy = center(tb)
        hit += any(inside((*center(c["box"]), 0, 0), tb, 0) for c in cands)
        cover += any(inside((cx, cy, 0, 0), c["box"], 0) and c["box"][2] * c["box"][3] <= 4 * max(tb[2] * tb[3], 64)
                     for c in cands)
    return hit / len(targets), cover / len(targets)


def selection_id(reply, count):
    """Accept a standalone answer on the final line, ignoring numbers in reasoning."""
    if not reply or not reply.strip():
        return None
    match = re.fullmatch(r"(\*\*|`|)([0-9]{1,9})\1", reply.strip().splitlines()[-1].strip())
    if match and int(match[2]) < count:
        return int(match[2])
    return None
