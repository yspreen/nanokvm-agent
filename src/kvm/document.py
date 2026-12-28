"""Visual capture of a single scrolling content rectangle. Never infer an unseen gap."""

import json
import math
import tempfile
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def gray(img):
    return np.asarray(img.convert("L"))


def align(a, b, method="verified"):
    """Return downward offset, zero for still, None for ambiguous/unsafe."""
    h, w = a.shape
    if a.shape != b.shape:
        return None
    diff = cv2.absdiff(a, b)
    if (diff > 32).mean() < 0.001 and diff.mean() < 4:
        return 0
    # Search in y only. Horizontal compression preserves single-pixel vertical shifts.
    width = min(w, 128)
    small = [cv2.resize(im, (width, h), interpolation=cv2.INTER_AREA) for im in (a, b)]
    band = max(32, h // 4)
    limit = h - band
    # Independent anchors at opposite ends of the common area.
    offsets = []
    for hay, needle in [(small[0], small[1][:band]), (small[1], small[0][-band:])]:
        if needle.std() < 5:
            return None
        scores = cv2.matchTemplate(hay, needle, cv2.TM_CCOEFF_NORMED).ravel()
        pos = int(scores.argmax())
        peak = scores[pos]
        scores[max(0, pos - 2) : pos + 3] = -1
        if peak < 0.85 or peak - scores.max() < 0.045:
            return None
        offsets.append(pos if not offsets else limit - pos)
        if method == "single":
            break
    d = offsets[0]
    if d < 1 or len(set(offsets)) != 1:
        return None
    if method == "single":
        return d
    old, new = a[d:], b[:-d]
    # Reject a wrong match even if the two anchors happen to agree.
    error = cv2.absdiff(old, new)
    if error.mean() > 7 or (error > 40).mean() > 0.012:
        return None
    if method == "flow":
        pts = cv2.goodFeaturesToTrack(old, 60, 0.01, 8)
        if pts is None or len(pts) < 6:
            return None
        target, ok, _ = cv2.calcOpticalFlowPyrLK(
            old, new, pts, None, winSize=(13, 13), maxLevel=1
        )
        if ((np.linalg.norm(target - pts, axis=2) < 1) & (ok == 1)).mean() < 0.8:
            return None
    return d


class Stitch:
    def __init__(self, img, method="verified"):
        self.method = method
        self.parts = [img]
        self.last = gray(img)
        self.height = img.height
        self.recovered = 0
        self.header = 0

    def push(self, images):
        """Try the latest view, then bisect history if a large step lost overlap."""
        end = images[-1]
        nxt = gray(end)
        d = align(self.last[self.header :], nxt[self.header :], self.method)
        if d is None and not self.header and self.method != "single":
            # A textured, stationary top strip may cover moving content. Keep it once.
            delta = cv2.absdiff(self.last, nxt)
            moved = np.flatnonzero((delta > 32).mean(axis=1) > 0.04)
            if len(moved) and 12 <= moved[0] <= len(nxt) // 4:
                top = int(moved[0])
                if self.last[:top].std() > 10 and delta[:top].mean() < 3:
                    trial = align(self.last[top:], nxt[top:], self.method)
                    if trial:
                        self.header = top
                        d = trial
        if d is None and len(images) > 1:
            mid = len(images) // 2
            left = self.push(images[:mid])
            if left is None:
                return None
            right = self.push(images[mid:])
            if right is None:
                return None
            self.recovered += 1
            return left + right
        if d:
            self.parts.append(end.crop((0, end.height - d, end.width, end.height)))
            self.height += d
            self.last = nxt
        return d

    def tiles(self, maximum=2048):
        width = self.parts[0].width
        it = iter(self.parts)
        part = next(it)
        pos = 0
        for y in range(0, self.height, maximum):
            out = Image.new("RGB", (width, min(maximum, self.height - y)))
            filled = 0
            while filled < out.height:
                if pos == part.height:
                    part = next(it)
                    pos = 0
                n = min(part.height - pos, out.height - filled)
                out.paste(part.crop((0, pos, width, pos + n)), (0, filled))
                pos += n
                filled += n
            yield out


def budget(h, rate, fraction=0.74):
    return min(12, max(1, int(h * fraction / rate))) if rate else 1


def capture(
    k,
    region,
    max_scrolls=60,
    max_seconds=45,
    output="images",
    end_text="",
    *,
    top=False,
    fraction=0.74,
    method="verified",
):
    """Consume a fixed content area, stopping on uncertainty. OCR never gates wheel input.
    top=True first scrolls the pane to its beginning (live stream only; scripts do it otherwise)."""
    if output not in ("images", "both", "text", "contact_sheet") or not (
        1 <= max_scrolls <= 500 and 0 < max_seconds <= 300
    ):
        raise ValueError("invalid output or capture limit")
    start = time.monotonic()
    deadline = start + max_seconds
    x, y, w, h = region
    first = k.screenshot()
    if (
        x < 0
        or y < 0
        or w < 96
        or h < 128
        or x + w > first.width
        or y + h > first.height
    ):
        raise ValueError("select a content-only rectangle at least 96x128")
    box = (x, y, x + w, y + h)
    live = getattr(k, "live", None)
    partial = None
    if live:
        from kvm.scan import Scanner

        reason, scan = "scroll limit", Scanner(live, box, deadline)
        doc = None
        try:
            with scan:
                if top:
                    scan.top()
                for part in scan.down(max_scrolls):
                    if doc is None:
                        doc = Stitch(part)
                    else:
                        doc.parts.append(part)
                        doc.height += part.height
                    if doc.height * w > 65_000_000:
                        reason = "time or pixel limit"
                        break
                else:
                    reason = scan.reason
        except LookupError as exc:
            reason = "ambiguous overlap: " + str(exc)
        except Exception as exc:
            reason = "capture interrupted: " + (str(exc) or type(exc).__name__)
        doc = doc or Stitch(first.crop(box))
        steps, frames = len(scan.latency), None
    else:
        if top:
            raise ValueError("top needs the live stream; use a script with scroll top")
        if hasattr(k, "url") and not (x <= first.width // 2 < x + w and y <= first.height // 2 < y + h):
            raise ValueError("NanoKVM may send wheel input at screen center; center the document first")
        k.move(x + w // 2, y + h // 2)
        img = k.screenshot()
        if img.size != first.size:
            raise RuntimeError("resolution changed")
        doc = Stitch(img.crop(box), method)
        reason = "scroll limit"
        rate = None
        still = steps = frames = 0
        try:
            for _ in range(max_scrolls):
                if time.monotonic() >= deadline or doc.height * w > 65_000_000:
                    reason = "time or pixel limit"
                    break
                n = 1 if still else budget(h - doc.header, rate, fraction)
                steps += 1
                k.scroll(n)
                if not hasattr(k, "synthetic"):
                    time.sleep(0.22)
                snap = k.screenshot()
                if snap.size != first.size:
                    reason = "resolution change"
                    break
                crop = snap.crop(box)
                frames += 1
                d = doc.push([crop])
                if d is None:
                    partial = crop
                    reason = "ambiguous overlap"
                    break
                if d == 0:
                    still += 1
                    if still >= 2:
                        reason = "motion stopped"
                        break
                    if not hasattr(k, "synthetic"):
                        time.sleep(0.25)
                else:
                    still = 0
                    rate = max(d / n, 0.85 * (rate or 0))
        except Exception as exc:
            reason = "capture interrupted: " + type(exc).__name__
    elapsed = time.monotonic() - start
    folder = Path(tempfile.mkdtemp(prefix="kvm-document-"))
    files = []
    thumbs = []
    if partial:
        partial.save(folder / "unmatched.png")
    for i, tile in enumerate(doc.tiles()):
        name = folder / f"{i:04}.png"
        tile.save(name, compress_level=1)
        files.append(str(name))
        if output == "contact_sheet":
            tile.thumbnail((320, 640))
            thumbs.append(tile)
    if thumbs:
        sheet = Image.new(
            "RGB",
            (320 * min(4, len(thumbs)), 640 * math.ceil(len(thumbs) / 4)),
            "white",
        )
        for i, tile in enumerate(thumbs):
            sheet.paste(tile, (320 * (i % 4), 640 * (i // 4)))
        sheet.save(folder / "overview.jpg", quality=90)
    ocr_error = None
    text_path = None
    if output in ("text", "both") or end_text:
        try:
            from kvm.ocr import ocr, rows

            lines = []
            # Overlapping ~1000 px windows (Vision reads small text far better than in 2048 px tiles);
            # each line belongs to the window holding its center.
            for start in range(0, doc.height, 1000):
                upper = max(0, start - 40)
                bottom = min(doc.height, start + 1040)
                window = Image.new("RGB", (w, bottom - upper))
                for j in range(upper // 2048, (bottom - 1) // 2048 + 1):
                    with Image.open(files[j]) as piece:
                        window.paste(piece, (0, j * 2048 - upper))
                for row in rows(ocr(window)):
                    cy = upper + row[0]["box"][1] + row[0]["box"][3] / 2
                    if start <= cy < start + 1000:
                        lines.append("  ".join(item["text"] for item in row))
            text_path = str(folder / "document.txt")
            Path(text_path).write_text("\n".join(lines))
        except Exception as exc:
            text_path = None
            lines = []
            ocr_error = type(exc).__name__
    confirmed = bool(
        end_text.strip()
        and reason == "motion stopped"
        and any(end_text.strip() == line.strip() for line in lines[-8:])
    )
    result = dict(
        status="end_marker_found" if confirmed else "incomplete",
        reason=reason,
        height=doc.height,
        scrolls=steps,
        frames=frames,
        recovered=doc.recovered,
        sticky_top=doc.header,
        capture_seconds=round(elapsed, 3),
        total_seconds=round(time.monotonic() - start, 3),
        directory=str(folder),
        tiles=files,
        text=text_path,
        ocr_error=ocr_error,
        overview=str(folder / "overview.jpg") if thumbs else None,
    )
    (folder / "manifest.json").write_text(json.dumps(result, indent=2))
    return result
