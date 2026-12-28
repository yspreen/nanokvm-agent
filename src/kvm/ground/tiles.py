"""Parallel tiles: overlapping native-resolution tiles, all asked at once "is it here? x,y + confidence", best wins.

KVM_VARIANT keys: cols=3 rows=3 overlap=0.15 (fraction of a tile, each side) finish=none|point (re-ask on a crop around the winner)
"""
import re
from kvm.ground.narrowutil import variant, par, point, grow, clamp, yes


def locate(img, instruction, ctx):
    o = variant(cols=3, rows=3, overlap=0.15, finish="none")
    W, H = img.size
    tw, th = W / o["cols"], H / o["rows"]
    tiles = [grow((i * tw, j * th, (i + 1) * tw, (j + 1) * th), o["overlap"], W, H) for j in range(o["rows"]) for i in range(o["cols"])]
    ans = par(ctx, [(f"This image is one {b[2] - b[0]}x{b[3] - b[1]} pixel tile of a larger screenshot. "
                     f"Target element: {instruction}.\nIs the target element visible in this tile? If yes, reply `yes x,y c`: "
                     "its center in this tile's pixels and your confidence 1-5 "
                     "that it is exactly the requested element. If not, reply `no`.",
                     [img.crop(b)]) for b in tiles])
    best = None
    for b, a in zip(tiles, ans):
        m = re.findall(r"\byes[\s:(]*(\d+)\s*,\s*(\d+)\W+([1-5])\b", a.lower())
        if not m:
            continue
        x, y, c = map(int, m[-1])
        if x >= b[2] - b[0] or y >= b[3] - b[1] or not yes(a):
            continue
        edge = min(x, y, b[2] - b[0] - x, b[3] - b[1] - y)  # tie-break: farther from the tile edge = less likely cut off
        if best is None or (c, edge) > best[0]:
            best = ((c, edge), b[0] + x, b[1] + y)
    if not best:
        return {"x": None, "raw": ans}
    x, y = best[1], best[2]
    if o["finish"] == "point":
        x, y = point(ctx, img, clamp((x - 200, y - 120, x + 200, y + 120), W, H), instruction) or (x, y)
    return {"x": x, "y": y, "conf": best[0][0], "yes": sum(map(yes, ans)), "variant": o}
