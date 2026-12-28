"""The user's idea: narrow down by quadrants, then click.

KVM_VARIANT keys:
  mode=yesno   4 parallel "is it fully visible here? yes/no" calls per level; 0 or 2+ yeses -> one "which quadrant" call.
  mode=ctx     like yesno, but each call also gets the whole screen with that quadrant outlined (crop loses context).
  mode=choice  one call per level: "which quadrant 1-4", the split drawn on the current region.
  overlap=0.15 each quadrant reaches this fraction of its size past the split line (targets on the line stay whole).
  levels=3     narrowing depth.
  finish=center|point   click the final region's center, or one coordinate call inside it.
"""
from PIL import ImageDraw
from kvm.ground.narrowutil import variant, par, ask, view, center, point, clamp, num, yes, label, blend_lines


def quads(box, ov):
    x0, y0, x1, y1 = box
    mx, my, ex, ey = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2 * ov, (y1 - y0) / 2 * ov
    return [clamp(b, x1, y1) for b in [(x0, y0, mx + ex, my + ey), (mx - ex, y0, x1, my + ey),
                               (x0, my - ey, mx + ex, y1), (mx - ex, my - ey, x1, y1)]]


def outlined(img, box, long=1280):
    v, s = view(img, (0, 0, *img.size), long)
    ImageDraw.Draw(v).rectangle([c * s for c in box], outline=(255, 0, 0), width=3)
    return v


def choose(ctx, img, box, instruction):
    """Which quadrant (0-3) of box holds the target: split + numbers drawn on the region."""
    v, _ = view(img, box)
    w, h = v.size
    v = blend_lines(v, [(w / 2, 0, w / 2, h), (0, h / 2, w, h / 2)], width=3, alpha=200)
    d = ImageDraw.Draw(v)
    for i, (x, y) in enumerate([(6, 6), (w - 34, 6), (6, h - 40), (w - 34, h - 40)]):
        label(d, (x, y), str(i + 1), 28)
    txt = ask(ctx, f"The image is split into 4 numbered quadrants by magenta lines: 1 top-left, 2 top-right, "
                   f"3 bottom-left, 4 bottom-right. Target element: {instruction}. Which quadrant contains it?\n"
                   "If it sits on a line, pick the quadrant holding most of it. Reply with only the number 1-4.", [v])
    n = num(txt)
    return n - 1 if n in range(1, 5) else None


def locate(img, instruction, ctx):
    o = variant(mode="yesno", overlap=0.15, levels=3, finish="center")
    box, trace = (0, 0, *img.size), []
    for _ in range(o["levels"]):
        qs = quads(box, o["overlap"])
        if o["mode"] == "yesno":
            ans = par(ctx, [(f"This image is a crop of a larger screenshot. Target element: {instruction}.\n"
                             "Is the target element fully visible in this crop? Answer only yes or no.", [view(img, q)[0]]) for q in qs])
        elif o["mode"] == "ctx":
            ans = par(ctx, [(f"Image 1 is the whole screen with a red rectangle; image 2 zooms into that rectangle. "
                             f"Target element: {instruction}.\nIs the target element fully inside the red rectangle? "
                             "Answer only yes or no.", [outlined(img, q), view(img, q)[0]]) for q in qs])
        if o["mode"] in ("yesno", "ctx"):
            yes_ = [i for i, a in enumerate(ans) if yes(a)]
            i = yes_[0] if len(yes_) == 1 else choose(ctx, img, box, instruction)
            if i is None:
                return {"x": None, "trace": " ".join(trace), "variant": o}
            trace.append("".join("y" if k in yes_ else "n" for k in range(4)) + str(i + 1))
        else:
            i = choose(ctx, img, box, instruction)
            if i is None:
                return {"x": None, "trace": " ".join(trace), "variant": o}
            trace.append(str(i + 1))
        box = qs[i]
    p = point(ctx, img, box, instruction) if o["finish"] == "point" else None
    r = {"x": p[0], "y": p[1]} if p else center(box)
    return {**r, "box": box, "trace": " ".join(trace), "variant": o}
