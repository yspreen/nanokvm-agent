"""Bounded KVM recipes. Parse the entire recipe before sending any input."""

import re
import time
from kvm.document import capture, gray, align

KEYS = dict(
    alt="AltLeft",
    ctrl="ControlLeft",
    shift="ShiftLeft",
    win="MetaLeft",
    down="ArrowDown",
    up="ArrowUp",
    left="ArrowLeft",
    right="ArrowRight",
    enter="Enter",
    tab="Tab",
    esc="Escape",
    escape="Escape",
    delete="Delete",
    backspace="Backspace",
    home="Home",
    end="End",
    space="Space",
    pageup="PageUp",
    pagedown="PageDown",
)
KEYS.update({f"f{i}": f"F{i}" for i in range(1, 13)})
KEYS.update({c: "Key" + c.upper() for c in "abcdefghijklmnopqrstuvwxyz"})


def parse(source):
    if len(source) > 4096:
        raise ValueError("recipe too long")
    lines = [
        " ".join(s.lower().split()) for s in re.split(r"[;\n]", source) if s.strip()
    ]
    count = 1
    if lines and (m := re.fullmatch(r"repeat (\d+)x", lines[-1])):
        count = int(m[1])
        lines.pop()
    if not lines or not 1 <= count <= 20 or len(lines) * count > 100:
        raise ValueError("use 1–20 passes and at most 100 total actions")
    actions = []
    for line in lines:
        if m := re.fullmatch(r"(double click|click) (\d+)[, ]+([0-9]+)", line):
            actions.append((m[1], int(m[2]), int(m[3])))
        elif line.startswith("hit "):
            keys = re.split(r"[ +]+", line[4:])
            if not 1 <= len(keys) <= 5 or any(k not in KEYS for k in keys):
                raise ValueError("unknown key chord: " + line)
            actions.append(("hit", *(KEYS[k] for k in keys)))
        elif line in (
            "scroll all the way up, capture all the way down",
            "capture all",
            "scroll top",
            "capture down",
        ):
            actions.append(("capture all" if "," in line else line,))
        elif (m := re.fullmatch(r"wait (\d+)ms", line)) and int(m[1]) <= 5000:
            actions.append(("wait", int(m[1])))
        else:
            raise ValueError("Unsupported script action. For one image use screenshot or zoom. "
                             "For scrolling use capture all or capture down with region=[x,y,w,h]. "
                             "For typing use type_text with language.")
    return actions, count


def top(k, region, size):
    x, y, w, h = region
    box = (x, y, x + w, y + h)

    def view():
        img = k.screenshot()
        if img.size != size:
            raise RuntimeError("resolution changed")
        return gray(img.crop(box))

    k.move(x + w // 2, y + h // 2)
    prev = view()
    still = 0
    for i in range(60):
        k.scroll(-1 if still else -12)
        time.sleep(0.45 if still else 0.30)
        new = view()
        still = still + 1 if align(prev, new) == 0 else 0
        if still == 2:
            return i + 1
        prev = new
    raise RuntimeError("top probe limit")


def run(k, source, region=None, output="images", end_text="", dry_run=False):
    actions, count = parse(source)
    needs = any(a[0] in ("capture all", "capture down", "scroll top") for a in actions)
    if output not in ("images", "both", "text", "contact_sheet"):
        raise ValueError("invalid output")
    if needs and (
        not region or len(region) != 4 or not all(type(v) == int for v in region)
    ):
        raise ValueError("provide region=[x,y,w,h] separately from the script (CLI --region x,y,w,h)")
    if needs:
        x, y, w, h = region
        if min(x, y) < 0 or w < 96 or h < 128:
            raise ValueError("invalid region")
    if dry_run:
        return dict(actions=actions, passes=count, region=region)
    size = k.screenshot().size
    W, H = size
    live = getattr(k, "live", None)
    if needs and not (x + w <= W and y + h <= H and (live or x <= W // 2 < x + w and y <= H // 2 < y + h)):
        raise ValueError("region must be on screen (and include screen center without a live stream)")
    for op, *args in actions:
        if op.endswith("click") and not (args[0] < W and args[1] < H):
            raise ValueError("click outside screen")
    log = []
    for i in range(count):
        for op, *args in actions:
            item = {"pass": i + 1, "action": op}
            log.append(item)
            try:
                if op == "wait":
                    time.sleep(args[0] / 1000)
                    continue
                if k.screenshot().size != size:
                    raise RuntimeError("resolution changed")
                if op.endswith("click"):
                    k.click(*args, clicks=2 if op == "double click" else 1)
                    time.sleep(0.5)
                elif op == "hit":
                    k.keys(*args)
                    time.sleep(0.4 if "F4" in args else 0.12)
                elif live and op == "scroll top":
                    from kvm.scan import Scanner

                    with Scanner(live, (x, y, x + w, y + h), time.monotonic() + 45) as scan:
                        scan.top()
                else:
                    if op != "capture down" and not live:
                        item["up_inputs"] = top(k, region, size)
                    if op != "scroll top":
                        doc = capture(k, region, output=output, end_text=end_text, top=bool(live) and op == "capture all")
                        item["document"] = doc
                        if (
                            doc["reason"] != "motion stopped"
                            or doc["ocr_error"]
                            or (end_text and doc["status"] != "end_marker_found")
                        ):
                            raise RuntimeError("capture unconfirmed")
            except Exception as exc:
                return dict(
                    status="stopped",
                    error=str(exc) if type(exc) is RuntimeError else type(exc).__name__,
                    steps=log,
                )
    return dict(status="finished", steps=log)
