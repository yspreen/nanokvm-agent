"""Baseline: one model call on the whole (downscaled) screenshot, asking for pixel coordinates."""
from kvm.ground.zoomutil import ask_point, result

WIDTH, FMT, EFFORT = 1280, "px", "low"


def locate(img, instruction, ctx):
    return result(ask_point(ctx, img, instruction, width=WIDTH, fmt=FMT, effort=EFFORT))
