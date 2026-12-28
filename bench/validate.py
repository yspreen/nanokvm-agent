"""Check every bench task against the sim: the target exists, is unique, is on screen, and a real click
(sent through the KVM MCP protocol) at its center lands on it (elementFromPoint + closest('[data-t]')).
Tasks with "scroll": true start below the fold; we wheel down at (target x, 540) until the click lands.

uv run python bench/validate.py [--port 8771] [--tasks bench/tasks_hard.json] [--scene x.html]
"""
import argparse, collections, json, pathlib, sys
import httpx
from kvm.client import KVM

ROOT = pathlib.Path(__file__).resolve().parent
W, H = 1920, 1080


def check(kvm, sim, t):
    httpx.post(f"{sim}/sim/load", json={"url": (ROOT / "scenes" / t["scene"]).as_uri()}, timeout=60)
    for _ in range(60 if t.get("scroll") else 1):
        boxes = httpx.get(f"{sim}/sim/boxes").json()
        same = [b for b in boxes if b["t"] == t["target"]]
        if not same:
            return "missing", None
        if len(same) > 1:
            return f"duplicate x{len(same)}", None
        b = same[0]
        cx, cy = b["x"] + b["w"] / 2, b["y"] + b["h"] / 2
        if b["w"] > 0 and b["h"] > 0 and b["x"] >= 0 and b["y"] >= 0 and b["x"] + b["w"] <= W and b["y"] + b["h"] <= H:
            kvm.click(cx, cy)
            hit = httpx.get(f"{sim}/sim/clicks").json()[-1]["t"]
            if hit == t["target"]:
                return None, b
        else:
            hit = "offscreen"
        if t.get("scroll"):
            kvm.move(min(max(cx, 1), W - 1), H / 2)
            kvm.scroll(2)
    return f"click hit {hit!r}", b


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8771)
    ap.add_argument("--tasks", default=str(ROOT / "tasks_hard.json"))
    ap.add_argument("--scene")
    a = ap.parse_args()
    tasks = json.loads(pathlib.Path(a.tasks).read_text())
    keys = {"scene", "target", "instruction", "kind", "difficulty"}
    sim, kvm = f"http://127.0.0.1:{a.port}", KVM(f"http://127.0.0.1:{a.port}")
    bad, sizes = 0, []
    for t in tasks:
        if a.scene and t["scene"] != a.scene:
            continue
        err, b = check(kvm, sim, t) if keys <= t.keys() else ("missing fields", None)
        wh = f"{b['w']:.0f}x{b['h']:.0f}" if b else "-"
        if b and not err:
            sizes.append(min(b["w"], b["h"]))
        bad += bool(err)
        print(f"{'FAIL' if err else 'ok  '} {wh:>9} {t['scene']}:{t['target']} {err or ''}", flush=True)
    if sizes:
        sizes.sort()
        print(f"min side px: min={sizes[0]:.0f} median={sizes[len(sizes) // 2]:.0f} max={sizes[-1]:.0f}")
    c = collections.Counter
    print("kinds", dict(c(t["kind"] for t in tasks)), "difficulty", dict(c(t["difficulty"] for t in tasks)),
          "scenes", len({t["scene"] for t in tasks}), "tasks", len(tasks))
    print(f"{bad} failing")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
