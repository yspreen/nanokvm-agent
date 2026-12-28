"""OCR + scroll-read benchmark against DOM ground truth, closed loop through the simulated NanoKVM.

uv run python bench/ocr_bench.py --port 8772 [--part ocr|read|cold|all] [--configs main|all] [--scenes ocr_bios,...]
(add `--with rapidocr-onnxruntime` after `uv run` to include the RapidOCR rows)
Start a sim first: uv run python -m kvm.sim about:blank 8772
OCR: screenshot each bench/scenes/ocr_*.html through the MCP protocol (JPEG q55), OCR the small (300x100) /
medium (800x400) panels and the full screen, CER vs. the DOM characters inside the region. Latency = median of 3 warm runs.
read: kvm.read.read() over each ocr_scroll_* container; word recall / extra words and CER of the stitched text vs. the DOM.
"""
import argparse, json, pathlib, statistics, subprocess, sys, time, unicodedata
from collections import Counter
import httpx
from playwright.sync_api import sync_playwright
from rapidfuzz.distance import Levenshtein
from kvm.client import KVM
from kvm.ocr import ocr, rows
import kvm.read as kread

ROOT = pathlib.Path(__file__).resolve().parent
CHARS_JS = """() => { const out = [], w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT), rg = document.createRange();
  let k = 0;
  for (let n; (n = w.nextNode()); k++) {
    const p = n.parentElement; if (!p || p.closest('script,style')) continue;
    const c = p.closest('.p'), cr = c ? c.getBoundingClientRect() : null, sc = p.closest('#s') ? 1 : 0;
    for (let i = 0; i < n.textContent.length; i++) {
      rg.setStart(n, i); rg.setEnd(n, i + 1); const r = rg.getBoundingClientRect();
      if (r.width < 0.5 || r.height < 0.5) continue;
      out.push([n.textContent[i], r.x, r.y, r.width, r.height, k, sc, cr ? [cr.x, cr.y, cr.right, cr.bottom] : null]);
    } } return out; }"""
REGIONS_JS = "() => Object.fromEntries([...document.querySelectorAll('[data-region]')].map(e => { const r = e.getBoundingClientRect(); return [e.dataset.region, [r.x, r.y, r.width, r.height]] }))"


def norm(s):
    return " ".join(unicodedata.normalize("NFKC", s).split())


def cer(hyp, ref):
    hyp, ref = norm(hyp), norm(ref)
    return Levenshtein.distance(hyp, ref) / max(1, len(ref))


def as_text(lines):
    return "\n".join(" ".join(l["text"] for l in r) for r in rows(lines))


def gt_lines(chars, keep):
    """Group DOM characters (in DOM order) into line fragments {text, box}; keep(char) filters."""
    frags = []
    for c, x, y, w, h, node, *_ in filter(keep, chars):
        f = frags[-1] if frags else None
        if f and f["node"] == node and abs(f["y"] - y) < 2:
            f["text"] += c; f["r"] = max(f["r"], x + w)
        else:
            frags.append({"text": c, "node": node, "y": y, "x": x, "r": x + w, "h": h})
    return [{"text": f["text"], "box": (f["x"], f["y"], f["r"] - f["x"], f["h"])} for f in frags if f["text"].strip()]


def visible_in(region):
    rx, ry, rw, rh = region
    def keep(ch):
        _, x, y, w, h, _, _, clip = ch
        inside = lambda a, b, c, d: x >= a - 1 and y >= b - 1 and x + w <= c + 1 and y + h <= d + 1
        return inside(rx, ry, rx + rw, ry + rh) and (clip is None or inside(*clip))
    return keep


CONFIGS = {  # name: kwargs for kvm.ocr.ocr, or a bench-only adapter
    "vision fast": dict(level="fast"),
    "vision fast 2x": dict(level="fast", scale=2),
    "vision accurate (default)": dict(),
    "vision accurate en-US": dict(langs=("en-US",)),
    "vision accurate +lc": dict(lc=True),
    "vision accurate 2x": dict(scale=2),
    "vision accurate 3x": dict(scale=3),
    "vision accurate gray": dict(prep="gray"),
    "vision accurate contrast": dict(prep="contrast"),
    "vision accurate ja+en": dict(langs=("ja-JP", "en-US")),
    "vision accurate auto-lang": dict(langs=None),
    "ocrmac accurate (old)": "ocrmac",
    "livetext (ocrmac)": "livetext",
    "rapidocr": dict(engine="rapid"),
    "rapidocr 2x": dict(engine="rapid", scale=2),
}
MAIN = ["vision fast", "vision accurate (default)", "vision accurate en-US", "vision accurate +lc", "vision accurate 2x",
        "vision accurate contrast", "vision accurate auto-lang", "ocrmac accurate (old)", "livetext (ocrmac)", "rapidocr"]


def run_cfg(cfg, img, region):
    if isinstance(cfg, dict):
        return ocr(img, region=region, **cfg)
    from ocrmac import ocrmac
    x, y, w, h = map(int, region)
    crop = img.crop((x, y, x + w, y + h))
    kw = dict(framework="livetext", unit="line") if cfg == "livetext" else dict(recognition_level="accurate", language_preference=["en-US"])
    return [{"text": t, "box": (x + bx * w, y + (1 - by - bh) * h, bw * w, bh * h)} for t, _, (bx, by, bw, bh) in ocrmac.OCR(crop, **kw).recognize()]


def bench_ocr(kvm, sim, page, scenes, configs):
    res = []
    for sc in scenes:
        url = (ROOT / "scenes" / f"{sc}.html").as_uri()
        page.goto(url); page.evaluate("document.fonts.ready")
        chars, regs = page.evaluate(CHARS_JS), page.evaluate(REGIONS_JS)
        regs["full"] = [0, 0, 1920, 1080]
        httpx.post(f"{sim}/sim/load", json={"url": url}, timeout=60)
        kvm.move(1919, 1079)  # keep the drawn pointer off the text
        img = kvm.screenshot()
        for size, region in regs.items():
            # score per panel (.p) so the reading order between side-by-side panels doesn't count as errors
            panels = {tuple(c[7]) for c in chars if c[7] and visible_in(region)(c)}
            for name in configs:
                cfg = CONFIGS[name]
                try:
                    run_cfg(cfg, img, region)  # warm-up
                except ImportError:
                    continue
                ts, out = [], None
                for _ in range(3):
                    t = time.perf_counter(); out = run_cfg(cfg, img, region); ts.append(time.perf_counter() - t)
                dist = n = dist2 = n2 = 0  # 2: whitespace ignored (CJK has no spaces; column gaps)
                for px, py, pr, pb in panels:
                    ref = norm(as_text(gt_lines(chars, lambda c: c[7] and tuple(c[7]) == (px, py, pr, pb) and visible_in(region)(c))))
                    hyp = [l for l in out if px <= l["box"][0] + l["box"][2] / 2 <= pr and py <= l["box"][1] + l["box"][3] / 2 <= pb]
                    h = norm(as_text(hyp))
                    dist += Levenshtein.distance(h, ref); n += len(ref)
                    dist2 += Levenshtein.distance(h.replace(" ", ""), ref.replace(" ", "")); n2 += len(ref.replace(" ", ""))
                r = {"scene": sc, "size": size, "config": name, "ms": round(statistics.median(ts) * 1000),
                     "cer": round(dist / max(1, n), 4), "cer_nows": round(dist2 / max(1, n2), 4), "chars": n}
                res.append(r)
                print(f"{sc:14s} {size:6s} {name:26s} {r['ms']:5d} ms  CER {r['cer']:.3f}  no-ws {r['cer_nows']:.3f}", flush=True)
    return res


def bench_read(kvm, sim, page, steps):
    res = []
    for step, sc in [(st, p.stem) for st in steps for p in sorted((ROOT / "scenes").glob("ocr_scroll_*.html"))]:
        kread.STEP = step
        url = (ROOT / "scenes" / f"{sc}.html").as_uri()
        page.goto(url); page.evaluate("document.fonts.ready")
        ref = gt_lines(page.evaluate(CHARS_JS), lambda ch: ch[6])  # all text inside the scroll container
        ref_rows = [" ".join(l["text"] for l in r) for r in rows(ref)]
        httpx.post(f"{sim}/sim/load", json={"url": url}, timeout=60)
        box = next(b for b in httpx.get(f"{sim}/sim/boxes").json() if b["t"] == "scroll")
        region = (box["x"], box["y"], box["w"], box["h"])
        t = time.perf_counter(); out = kread.read(kvm, region=region); dt = time.perf_counter() - t
        # word-level, so how a row is grouped doesn't matter: recall = GT words read, extra = duplicated/garbled words
        gt_w, out_w = Counter(norm("\n".join(ref_rows)).split()), Counter(norm(out["text"]).split())
        hit_w = sum((gt_w & out_w).values())
        r = {"scene": sc, "step": step, "pages": len(out["pages"]), "secs": round(dt, 2), "s_per_page": round(dt / len(out["pages"]), 2),
             "gt_words": sum(gt_w.values()), "recall": round(hit_w / sum(gt_w.values()), 4),
             "extra": round((sum(out_w.values()) - hit_w) / sum(gt_w.values()), 4), "missed": list((gt_w - out_w).elements())[:12],
             "cer": round(cer(out["text"], "\n".join(ref_rows)), 4), "notches": out["notches"], "end": out["end"]}
        res.append(r)
        print(json.dumps(r), flush=True)
    kread.STEP = steps[0]
    # scroll until a text is visible, then click it: closed-loop check through the sim
    for sc, needle, target in [("ocr_scroll_settings", "Reset network adapters", "r80"),
                               ("ocr_scroll_log", "license server unreachable", "needle"),
                               ("ocr_scroll_doc", "End of document", "end")]:
        httpx.post(f"{sim}/sim/load", json={"url": (ROOT / "scenes" / f"{sc}.html").as_uri()}, timeout=60)
        box = next(b for b in httpx.get(f"{sim}/sim/boxes").json() if b["t"] == "scroll")
        t = time.perf_counter(); out = kread.read(kvm, region=(box["x"], box["y"], box["w"], box["h"]), until=needle); dt = time.perf_counter() - t
        hit = None
        if out["found"]:
            x, y, w, h = out["found"]["box"]
            kvm.click(x + w / 2, y + h / 2)
            hit = httpx.get(f"{sim}/sim/clicks").json()[-1]["t"]
        r = {"scene": sc, "until": needle, "ok": hit == target, "hit": hit, "pages": len(out["pages"]), "secs": round(dt, 2)}
        res.append(r)
        print(json.dumps(r), flush=True)
    return res


def bench_cold():
    """Fresh-process cost: import + first OCR call + second call (what a one-shot CLI pays every time)."""
    code = ("import time;t=time.perf_counter();from PIL import Image;from kvm.ocr import ocr;"
            "img=Image.new('RGB',(800,400),'white');a=time.perf_counter();ocr(img,region=(0,0,800,400));b=time.perf_counter();"
            "ocr(img,region=(0,0,800,400));c=time.perf_counter();print(round((a-t)*1000),round((b-a)*1000),round((c-b)*1000))")
    imp, first, second = map(int, subprocess.check_output([sys.executable, "-c", code], text=True).split())
    r = {"import_ms": imp, "first_call_ms": first, "warm_call_ms": second}
    print(json.dumps(r))
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8772)
    ap.add_argument("--part", default="all")
    ap.add_argument("--configs", default="main")
    ap.add_argument("--steps", default="0.7", help="read(): fractions of the region height per scroll, e.g. 0.5,0.7,0.9")
    ap.add_argument("--scenes", help="comma list, default: all non-scroll ocr_* scenes")
    a = ap.parse_args()
    sim = f"http://127.0.0.1:{a.port}"
    kvm, out = KVM(sim), {}
    scenes = a.scenes.split(",") if a.scenes else sorted(p.stem for p in (ROOT / "scenes").glob("ocr_*.html") if "scroll" not in p.stem)
    configs = list(CONFIGS) if a.configs == "all" else MAIN if a.configs == "main" else a.configs.split(",")
    if a.part in ("cold", "all"):
        out["cold"] = bench_cold()
    with sync_playwright() as pw:
        page = pw.chromium.launch().new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
        if a.part in ("ocr", "all"):
            out["ocr"] = bench_ocr(kvm, sim, page, scenes, configs)
            print("\nmean over scenes:")
            for name in configs:
                for size in ("small", "medium", "full"):
                    rs = [r for r in out["ocr"] if r["config"] == name and r["size"] == size]
                    if rs:
                        print(f"{name:26s} {size:6s} {statistics.median(r['ms'] for r in rs):6.0f} ms  CER {statistics.mean(r['cer'] for r in rs):.3f}")
        if a.part in ("read", "all"):
            out["read"] = bench_read(kvm, sim, page, [float(x) for x in a.steps.split(",")])
    dest = ROOT / "results" / f"ocr-{a.part}-{a.configs if a.configs in ('main', 'all') else 'custom'}.json"
    dest.parent.mkdir(exist_ok=True)
    dest.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
