"""Closed-loop grounding benchmark against the simulated NanoKVM.

uv run python bench/run.py --strategy direct --port 8770 [--tasks bench/tasks.json] [--model sonnet] [--limit N] [--filter kind=icon]
Start a sim first: uv run python -m kvm.sim about:blank 8770
Success = the real click (sent through the KVM MCP protocol) lands on the element with data-t == target.
"""
import argparse, json, pathlib, statistics, sys, time, traceback
from concurrent.futures import ThreadPoolExecutor
import httpx
from kvm.client import KVM
from kvm.ground import Ctx, get

ROOT = pathlib.Path(__file__).resolve().parent


def run_task(kvm, sim, locate, task, model):
    httpx.post(f"{sim}/sim/load", json={"url": (ROOT / "scenes" / task["scene"]).as_uri()}, timeout=60)
    img = kvm.screenshot()
    ctx = Ctx(kvm, model)
    t = time.time()
    try:
        r = locate(img, task["instruction"], ctx)
    except Exception as e:
        r = {"x": None, "error": f"{type(e).__name__}: {e}"}
        traceback.print_exc()
    dt = time.time() - t
    hit = None
    if r.get("x") is not None:
        kvm.click(r["x"], r["y"])
        clicks = httpx.get(f"{sim}/sim/clicks").json()
        hit = clicks[-1]["t"] if clicks else None
    boxes = {b["t"]: b for b in httpx.get(f"{sim}/sim/boxes").json()}
    b = boxes.get(task["target"])
    dist = None
    if b and r.get("x") is not None:
        dist = round(((r["x"] - (b["x"] + b["w"] / 2)) ** 2 + (r["y"] - (b["y"] + b["h"] / 2)) ** 2) ** 0.5)
    return {**task, "ok": hit == task["target"], "hit": hit, "x": r.get("x"), "y": r.get("y"), "dist": dist,
            "secs": round(dt, 2), "calls": ctx.calls, "llm_s": round(ctx.llm_s, 2),
            "target_wh": (round(b["w"]), round(b["h"])) if b else None,
            **{k: v for k, v in r.items() if k not in ("x", "y")}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--strategy", required=True)
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--tasks", default=str(ROOT / "tasks.json"))
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--filter", help="key=value on task fields")
    ap.add_argument("--out")
    a = ap.parse_args()
    tasks = json.loads(pathlib.Path(a.tasks).read_text())
    if a.filter:
        k, v = a.filter.split("=", 1)
        tasks = [t for t in tasks if str(t.get(k)) == v]
    tasks = tasks[: a.limit] if a.limit else tasks
    sim = f"http://127.0.0.1:{a.port}"
    kvm, locate = KVM(sim), get(a.strategy)
    rows = []
    for t in tasks:
        row = run_task(kvm, sim, locate, t, a.model)
        rows.append(row)
        print(f"{'OK ' if row['ok'] else 'MISS'} {row['secs']:6.2f}s calls={row['calls']:2d} d={row['dist']} hit={row['hit']} | {t['scene']} :: {t['instruction']}", flush=True)
    acc = sum(r["ok"] for r in rows) / len(rows)
    summary = {"strategy": a.strategy, "model": a.model, "n": len(rows), "acc": round(acc, 3),
               "median_s": round(statistics.median(r["secs"] for r in rows), 2),
               "mean_calls": round(statistics.mean(r["calls"] for r in rows), 1)}
    print(json.dumps(summary))
    out = pathlib.Path(a.out or ROOT / "results" / f"{a.strategy}-{a.model}.json")
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"summary": summary, "rows": rows}, indent=1))


if __name__ == "__main__":
    main()
