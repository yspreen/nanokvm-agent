"""Direct guess on the whole screen, then re-ask on native-resolution crops centred on the guess, upscaled."""
from kvm.ground import direct
from kvm.ground.zoomutil import ask_point, fit_box, result

CROPS = (480,)  # crop width in screen px per refinement step, e.g. (640, 320) for a third call
UPSCALE = 2.0   # crop shown to the model at this many times native size
EFFORT = "low"


def locate(img, instruction, ctx):
    W, H = img.size
    p = ask_point(ctx, img, instruction, width=direct.WIDTH, fmt=direct.FMT, effort=EFFORT)
    trail = [p]
    for c in CROPS:
        if p is None:
            break
        box = fit_box(*p, c, c * H / W, W, H)
        p = ask_point(ctx, img, instruction, box, width=round((box[2] - box[0]) * UPSCALE), fmt=direct.FMT, effort=EFFORT) or p
        trail.append(p)
    return result(p, trail=[t and (round(t[0]), round(t[1])) for t in trail])
