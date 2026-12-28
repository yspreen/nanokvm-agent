"""N parallel direct samples on slightly different views (scales / shifted crops), then aggregate:
'cluster' = the point with most neighbours within RADIUS, averaged with them; 'median' = per-axis median."""
import math, statistics
from kvm.ground import direct
from kvm.ground.zoomutil import ask_point, pmap, result

WIDTHS = (1280, 1456, 1600, 1920, 1120)   # one sample per entry
SHIFT = 0       # >0: sample i also crops SHIFT px off a different side (corner jitter)
AGG, RADIUS = "cluster", 24
EFFORT = "low"


def _box(i, W, H):
    if not 0 < SHIFT < min(W, H):
        return None
    dx, dy = (SHIFT if i & 1 else 0), (SHIFT if i & 2 else 0)
    return (dx, dy, W - SHIFT + dx, H - SHIFT + dy)


def locate(img, instruction, ctx):
    W, H = img.size
    pts = [p for p in pmap(lambda iw: ask_point(ctx, img, instruction, _box(iw[0], W, H), iw[1], direct.FMT, effort=EFFORT),
                           enumerate(WIDTHS)) if p]
    if not pts:
        return result(None)
    if AGG == "median":
        p = statistics.median(x for x, _ in pts), statistics.median(y for _, y in pts)
    else:
        groups = [[q for q in pts if math.dist(c, q) <= RADIUS] for c in pts]
        best = max(groups, key=len)
        p = statistics.mean(x for x, _ in best), statistics.mean(y for _, y in best)
    return result(p, samples=[(round(x), round(y)) for x, y in pts])
