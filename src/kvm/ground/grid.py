"""Labeled-grid narrowing: draw a lettered/numbered grid, ask for the cell, zoom into it (+margin), repeat.

KVM_VARIANT keys: cols=6 rows=4 levels=3 margin=0.5 (of the cell, each side) labels=cell|edge finish=center|point
  labels=cell  "B3" in each cell's top-left corner;  labels=edge  letters along the top, numbers down the left.
"""
import re
from PIL import ImageDraw
from kvm.ground.narrowutil import variant, ask, view, center, point, grow, label, blend_lines

COLS = "ABCDEFGHIJKL"


def locate(img, instruction, ctx):
    o = variant(cols=6, rows=4, levels=3, margin=0.5, labels="cell", finish="center")
    C, R = o["cols"], o["rows"]
    if not 1 <= C <= len(COLS) or R < 1 or o["levels"] < 1:
        raise ValueError("Invalid grid dimensions or depth")
    box, trace = (0, 0, *img.size), []
    for _ in range(o["levels"]):
        v, s = view(img, box, 1280)
        w, h = v.size
        v = blend_lines(v, [(w * i / C, 0, w * i / C, h) for i in range(1, C)] + [(0, h * j / R, w, h * j / R) for j in range(1, R)])
        d, fs = ImageDraw.Draw(v), max(14, round(min(w / C, h / R) / 7))
        for i in range(C):
            for j in range(R):
                if o["labels"] == "cell":
                    label(d, (w * i / C + 4, h * j / R + 3), f"{COLS[i]}{j + 1}", fs)
                elif j == 0 or i == 0:  # edge labels
                    if j == 0:
                        label(d, (w * (i + .5) / C - fs / 3, 3), COLS[i], fs)
                    if i == 0:
                        label(d, (4, h * (j + .5) / R - fs / 2), str(j + 1), fs)
        how = ("Each cell is labeled in its top-left corner" if o["labels"] == "cell"
               else "Columns are lettered along the top edge, rows numbered down the left edge")
        txt = ask(ctx, f"A {C}x{R} grid (magenta lines) is drawn over this screenshot. {how}. "
                       f"Target element: {instruction}. Which cell contains its center?\nReply with only the cell, like B3.", [v])
        m = (re.findall(rf"\b([A-{COLS[C - 1]}])\s*(\d+)\b", txt.upper()) or [None])[-1]
        if not m or not 1 <= int(m[1]) <= R:
            return {"x": None, "raw": txt, "trace": " ".join(trace), "variant": o}
        i, j = COLS.index(m[0]), int(m[1]) - 1
        trace.append(f"{COLS[i]}{j + 1}")
        cw, ch = (box[2] - box[0]) / C, (box[3] - box[1]) / R
        cell = (box[0] + i * cw, box[1] + j * ch, box[0] + (i + 1) * cw, box[1] + (j + 1) * ch)
        box = grow(cell, o["margin"], *img.size)
    p = point(ctx, img, box, instruction) if o["finish"] == "point" else None
    r = {"x": p[0], "y": p[1]} if p else center(cell)
    return {**r, "box": box, "trace": " ".join(trace), "variant": o}
