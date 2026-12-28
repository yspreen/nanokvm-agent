"""ZoomClick (arXiv 2512.05941), training-free iterative zoom.

Pre-zoom: one global prediction plus one per 2x2 tile, all in parallel. If a tile's prediction lands near the
global one, start from that tile (viewport = tile, point = tile's answer), else from the whole screen.
Then zoom: shrink the viewport by RHO around the current point, in ORIGINAL screen coordinates (no drift),
shift it back inside the screen at borders, never below MIN_W wide; stop at DEPTH steps or at MIN_W.
"""
import math
from kvm.ground.zoomutil import ask_point, fit_box, pmap, result

RHO, MIN_W, DEPTH = 0.5, 480, 2
WIDTH = 1280   # every viewport is shown to the model at this width (crops get upscaled)
AGREE = 0.08   # tile and global agree if closer than this fraction of the screen diagonal
EFFORT = "low"


def locate(img, instruction, ctx):
    W, H = img.size
    tiles = [(x, y, right, bottom)
             for y, bottom in ((0, H // 2), (H // 2, H))
             for x, right in ((0, W // 2), (W // 2, W))
             if x < right and y < bottom and (right - x, bottom - y) != img.size]
    g, *tp = pmap(lambda b: ask_point(ctx, img, instruction, b, WIDTH, effort=EFFORT), [None] + tiles)
    near = [(math.dist(g, t), t) for t in tp if g and t]
    d, t = min(near, default=(math.inf, None))
    if d < AGREE * math.hypot(W, H):
        p, vw, start = t, (W + 1) // 2, "tile"
    elif g is None and any(tp):
        p, vw, start = next(t for t in tp if t), W, "tile-fallback"
    else:
        p, vw, start = g, W, "global"
    trail = [p]
    for _ in range(DEPTH):
        if p is None or vw <= MIN_W:
            break
        vw = max(vw * RHO, MIN_W)
        p = ask_point(ctx, img, instruction, fit_box(*p, vw, vw * H / W, W, H), WIDTH, effort=EFFORT) or p
        trail.append(p)
    return result(p, start=start,
                  trail=[q and (round(q[0]), round(q[1])) for q in trail])
