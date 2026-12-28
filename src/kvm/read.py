"""Scroll a screen region and read all of it: OCR each page, stitch, stop at the end (or when a text shows up).

Pages are stitched by the measured pixel shift between consecutive screenshots (template matching), so
repeated identical lines (logs) are neither dropped nor duplicated. Every line gets a content-space y
(page offset + y on screen); a line is new unless one was already kept at the same content position, so the
overlap between pages also fills in lines OCR missed on the previous page. Lines in the bottom MARGIN are left to
the next page (may be cut). Notches per scroll are calibrated from the measured shift to move STEP of the height.
"""
import time
import cv2, numpy as np
from rapidfuzz import fuzz
from kvm.ocr import ocr, rows

STEP = 0.7     # fraction of the region height to scroll per page (30% overlap)
MARGIN = 40    # px at the bottom of a page left to the next page (lines there may be cut off)


def _gray(img, region):
    x, y, w, h = region
    return np.asarray(img.convert("L").crop((x, y, x + w, y + h)))[:, :-24]  # drop the right strip (pointer, scrollbar)


def _shift(a, b):
    """How far content moved up from page a to page b (px), or None if it can't be matched."""
    h = a.shape[0]
    bh = max(24, h // 6)
    bands = [y for y in range(h - bh, -1, -8) if a[y:y + bh].std() > 10]  # lowest textured band first
    if not bands:
        return None
    y0 = bands[0]
    res = cv2.matchTemplate(b, a[y0:y0 + bh], cv2.TM_CCOEFF_NORMED)
    _, score, _, loc = cv2.minMaxLoc(res)
    return y0 - loc[1] if score > 0.85 else None


def _hit(needle, text):
    n, t = needle.lower(), text.lower()
    return n in t or (len(t) >= 0.8 * len(n) and fuzz.partial_ratio(n, t) >= 90)


def find(lines, needle):
    """First run of OCR lines on one visual row whose joined text matches needle (Vision often splits a row):
    {text, box} with the union box, or None."""
    for r in rows(lines):
        for k in range(1, len(r) + 1):  # shortest run first
            for i in range(len(r) - k + 1):
                if _hit(needle, " ".join(l["text"] for l in r[i:i + k])):
                    bs = [l["box"] for l in r[i:i + k]]
                    x0, y0 = min(b[0] for b in bs), min(b[1] for b in bs)
                    return {"text": " ".join(l["text"] for l in r[i:i + k]),
                            "box": (x0, y0, max(b[0] + b[2] for b in bs) - x0, max(b[1] + b[3] for b in bs) - y0)}


def read(kvm, region=None, max_scrolls=20, notches=None, until=None, settle=0.25, **ocr_kw):
    """region: (x, y, w, h) screen px of the scrollable area (default: full screen).
    notches: wheel notches per scroll; None = calibrate (first scroll ~half a page, then STEP of the height).
    until: stop as soon as this text is fully visible; result["found"] = {text, box} in screen px.
    Returns {text, lines, pages:[{shift (px, None = unmatched), notches, ocr_ms, new, secs}], notches, end, found}."""
    t0 = time.perf_counter()
    x, y, w, h = region = tuple(map(int, region or (0, 0, *kvm.size)))
    kvm.move(x + w - 8, y + h // 2)  # right edge: over the scroll area, off the text
    img = kvm.screenshot()
    kept, pages, off, cut, ppn, found, end = [], [], 0, 0, None, None, False
    n = notches or max(1, round(h * 0.5 / 100))  # first guess: ~100 px per notch (Chrome/Windows)
    prev = None
    for i in range(max_scrolls + 1):
        used = n if prev is not None else 0
        if used:
            kvm.scroll(n)
            time.sleep(settle)
            img = kvm.screenshot()
        g = _gray(img, region)
        s = meas = 0 if prev is None else _shift(prev, g)
        if prev is not None and (s == 0 or (s is None and np.abs(g.astype(int) - prev).mean() < 1)):
            end = True  # nothing moved: bottom reached
        if s is None and not end:
            s = h - MARGIN  # no overlap found: assume one page, ask for less next time
            n = max(1, n // 2)
        elif s and notches is None:
            ppn = max(ppn or 0, s / n)  # a short last scroll must not inflate the step
            n = max(1, int(STEP * h / ppn))
        off += 0 if end else s
        bottom = h if end or i == max_scrolls else h - MARGIN  # last page owns everything down to the edge
        top = max(0, min(cut - off - MARGIN, h // 2)) if i else 0  # >= half a page: Vision reads thin strips worse
        t = time.perf_counter()
        lines = ocr(img, region=(x, y + top, w, h - top), **ocr_kw)
        ocr_ms = round((time.perf_counter() - t) * 1000)
        new, vis = 0, []
        for l in lines:
            lx, ly, lw, lh = l["box"]
            cy = off + ly - y + lh / 2  # content-space center
            if top and ly - y - top < 2:
                continue  # cut off by the crop
            if ly + lh <= y + h - 2:
                vis.append(l)  # fully visible now
            if cy >= off + bottom:
                continue  # left to the next page
            if any(abs(k["cy"] - cy) < max(6, lh / 2) and min(k["box"][0] + k["box"][2], lx + lw) - max(k["box"][0], lx)
                   > 0.5 * min(k["box"][2], lw) for k in kept[-300:]):
                continue  # already read on an earlier page (same content position); overlap re-reads fill OCR misses
            kept.append({"text": l["text"], "cy": cy, "box": (lx, off + ly - y, lw, lh)})
            new += 1
        cut = off + bottom
        found = found or (until and find(vis, until))
        pages.append({"shift": meas, "notches": used, "ocr_ms": ocr_ms, "new": new,
                      "secs": round(time.perf_counter() - t0 - sum(p["secs"] for p in pages), 2)})
        prev = g
        if end or found:
            break
    text = "\n".join(" ".join(l["text"] for l in r) for r in rows(kept))
    return {"text": text, "lines": kept, "pages": pages, "notches": n, "end": end, "found": found}


def scroll_to(kvm, text, region=None, max_scrolls=30, **kw):
    """Scroll until `text` is visible; returns its screen box (x, y, w, h) or None."""
    f = read(kvm, region=region, max_scrolls=max_scrolls, until=text, **kw)["found"]
    return f and f["box"]
