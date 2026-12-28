"""Closed loop, like a human nudging the mouse: cheap first guess, move the pointer there, re-screenshot,
ask "is the pointer tip on it? if not, how far", repeat.

KVM_VARIANT keys:
  iters=3     max look-and-nudge rounds (0 = open-loop first guess, the baseline under the same miscalibration)
  calx=0 caly=0   simulated HID miscalibration: the pointer lands (calx, caly) px off from where we command it.
                  The returned point is where the pointer actually is, i.e. where a click through this HID would land.
  crop=560    side of the square crop (screen px) around the commanded point that the model sees, zoomed to 1120.
"""
import re
from kvm.ground import direct
from kvm.ground.narrowutil import variant, ask, view, clamp


def locate(img, instruction, ctx):
    o = variant(iters=3, calx=0, caly=0, crop=560)
    g = direct.locate(img, instruction, ctx)
    if g["x"] is None:
        return g
    cx = max(0, min(img.width - 1, g["x"]))
    cy = max(0, min(img.height - 1, g["y"]))
    trace = []

    def landing():
        return (max(0, min(img.width - 1, cx + o["calx"])),
                max(0, min(img.height - 1, cy + o["caly"])))

    for _ in range(o["iters"]):
        ctx.kvm.move(*landing())
        shot = ctx.kvm.screenshot()
        r = o["crop"] / 2
        box = clamp((cx - r, cy - r, cx + r, cy + r), *shot.size)
        v, _ = view(shot, box, 1120)
        txt = ask(ctx, f"This is a zoomed crop of a screen ({v.width}x{v.height} px). The mouse pointer is the white arrow; "
                       f"it clicks at its very tip (the arrow's top-left point). Target: {instruction}.\n"
                       "Reply `tip X,Y target X,Y`: the pointer tip's and the target center's pixel coordinates in this image.", [v])
        pts = re.findall(r"(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)", txt)
        if len(pts) < 2:
            break
        (tx, ty), (gx, gy) = [(float(a), float(b)) for a, b in pts[-2:]]
        if not all(0 <= x < v.width and 0 <= y < v.height for x, y in ((tx, ty), (gx, gy))):
            break
        dx = (gx - tx) * (box[2] - box[0]) / v.width
        dy = (gy - ty) * (box[3] - box[1]) / v.height
        trace.append(f"{dx:+.0f},{dy:+.0f}")
        x, y = landing()
        cx = min(img.width - 1, max(0, round(x + dx) - o["calx"]))
        cy = min(img.height - 1, max(0, round(y + dy) - o["caly"]))
        if abs(dx) + abs(dy) < 4:
            break
    x, y = landing()
    return {"x": x, "y": y, "guess": (g["x"], g["y"]), "trace": " | ".join(trace), "variant": o}
