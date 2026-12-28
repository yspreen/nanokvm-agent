"""Use the single-pass baseline until matched hard-scene results are available."""
from kvm.ground import direct


def locate(img, instruction, ctx):
    if not instruction.strip():
        return {"x": None, "reason": "empty description"}
    point = direct.locate(img, instruction, ctx)
    x, y = point.get("x"), point.get("y")
    if x is None:
        return point
    if not (isinstance(x, int) and isinstance(y, int)
            and 0 <= x < img.width and 0 <= y < img.height):
        return {"x": None, "reason": "invalid screen coordinates"}
    return point
