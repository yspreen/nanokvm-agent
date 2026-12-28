"""Fast OCR of a screen region -> [{text, conf, box:(x,y,w,h)}] in full-screen pixels, reading order.

Default engine: Apple Vision via pyobjc, called directly (no PNG round trip like ocrmac; the framework and
model stay warm for the life of the process). engine="rapid": RapidOCR/onnxruntime (Linux fallback,
`uv run --with rapidocr-onnxruntime`). Defaults come from bench/ocr_bench.py.

Cold start: macOS compiles the 'accurate' model for the Neural Engine once per OS build and executable name
(cache: ~/Library/Caches/python/com.apple.e5rt.e5bundlecache/<build>/), which takes ~37 s on an M4 Pro. While that
runs, ocr() answers at 'fast' from a child process after COLD_WAIT; call warm() at agent start to hide it.
"""
import sys, threading
from PIL import Image, ImageOps

_rapid = _compiling = None
AUTO_PX = 150_000  # px of crop below which auto language detection is as fast as en-US
COLD_WAIT = 2.0  # s. A cold Neural Engine model cache (first 'accurate' run per OS build and binary) takes 30-60 s.


def _vision(img, level, lc, langs):
    import objc, Quartz, Vision
    gray = img.mode == "L"
    img = img if gray else img.convert("RGB")
    w, h = img.size
    data = img.tobytes()
    cg = Quartz.CGImageCreate(w, h, 8, 8 if gray else 24, w * (1 if gray else 3),
                              Quartz.CGColorSpaceCreateDeviceGray() if gray else Quartz.CGColorSpaceCreateDeviceRGB(),
                              Quartz.kCGImageAlphaNone, Quartz.CGDataProviderCreateWithData(None, data, len(data), None),
                              None, False, Quartz.kCGRenderingIntentDefault)
    with objc.autorelease_pool():
        req = Vision.VNRecognizeTextRequest.alloc().init()
        req.setRecognitionLevel_(0 if level == "accurate" else 1)
        req.setUsesLanguageCorrection_(lc)
        if langs:
            req.setRecognitionLanguages_(langs)
        else:
            req.setAutomaticallyDetectsLanguage_(True)
        Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(cg, None).performRequests_error_([req], None)
        out = []
        for r in req.results() or []:
            c, b = r.topCandidates_(1)[0], r.boundingBox()  # normalized, bottom-left origin
            out.append((c.string(), c.confidence(), (b.origin.x * w, (1 - b.origin.y - b.size.height) * h,
                                                     b.size.width * w, b.size.height * h)))
        return out


_HOMO = str.maketrans("АВЕКМНОРСТХУаеорсухіјѕ", "ABEKMHOPCTXYaeopcyxijs")


def _latin(t):
    """Vision mixes Cyrillic look-alikes into Latin text ('CА (рееr'); fold them unless real Cyrillic is present."""
    cyr = {c for c in t if "\u0400" <= c <= "\u04ff"}
    return t.translate(_HOMO) if cyr and all(ord(c) in _HOMO for c in cyr) else t


def _rapidocr(img):
    global _rapid
    import numpy as np
    if _rapid is None:
        from rapidocr_onnxruntime import RapidOCR
        _rapid = RapidOCR()
    res, _ = _rapid(np.asarray(img.convert("RGB")))
    out = []
    for quad, text, conf in res or []:
        xs, ys = [p[0] for p in quad], [p[1] for p in quad]
        out.append((text, float(conf), (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))))
    return out


def _guarded(img, level, lc, langs):
    """Run Vision on a daemon thread; if 'accurate' is stuck compiling its model, answer at 'fast' meanwhile."""
    global _compiling
    if not (level == "accurate" and _compiling and _compiling.is_alive()):
        box = []
        t = threading.Thread(target=lambda: box.append(_vision(img, level, lc, langs)), daemon=True)
        t.start()
        t.join(COLD_WAIT if level == "accurate" else None)
        if box:
            return box[0]
        _compiling = t
    # Vision is serialized in-process behind the compile; a child process answers at 'fast' in ~0.4 s
    import json, subprocess
    code = ("import sys,json;from PIL import Image;from kvm.ocr import _vision;m,w,h,l=sys.argv[1:];print(json.dumps("
            "_vision(Image.frombytes(m,(int(w),int(h)),sys.stdin.buffer.read()),'fast',False,json.loads(l))))")
    return json.loads(subprocess.run([sys.executable, "-c", code, img.mode, str(img.width), str(img.height), json.dumps(langs)],
                                     input=img.tobytes(), capture_output=True, check=True).stdout)


def warm():
    """Start loading/compiling the 'accurate' model in the background; call once at agent start."""
    if sys.platform != "darwin":
        return
    threading.Thread(target=_vision, args=(Image.new("L", (96, 32), 255), "accurate", False, ["en-US"]), daemon=True).start()


def ocr(img, region=None, level="accurate", scale=1.0, lc=False, langs="auto", prep=None, engine=None):
    """img: PIL screenshot. region: (x, y, w, h) px crop. level: 'accurate' | 'fast' (Vision only).
    scale: upscale the crop first (tiny text). lc: Vision language correction (hurts paths/ids/hex).
    langs: 'auto' = language auto-detection for crops up to AUTO_PX; bigger ones run en-US (2-4x faster there) and
    are redone with auto-detection if >= 20% of lines come back low-confidence (Japanese etc.).
    None = always auto-detect; or an explicit list, e.g. ('ja-JP', 'en-US').
    prep: None | 'gray' | 'contrast' (grayscale + autocontrast). engine: 'vision' (macOS default) | 'rapid'."""
    ox = oy = 0
    if region:
        x, y, w, h = map(int, region)
        img, ox, oy = img.crop((x, y, x + w, y + h)), x, y
    if prep:
        img = ImageOps.grayscale(img)
        img = ImageOps.autocontrast(img, cutoff=1) if prep == "contrast" else img
    if scale != 1:
        img = img.resize((round(img.width * scale), round(img.height * scale)), resample=3)  # bicubic
    engine = engine or ("vision" if sys.platform == "darwin" else "rapid")
    if engine == "vision":
        auto = langs == "auto" and level == "accurate"
        if auto and img.width * img.height <= AUTO_PX * scale * scale:
            langs = None  # small crop: auto-detect costs nothing extra here
        raw = _guarded(img, level, lc, ["en-US"] if langs == "auto" else list(langs or ()))
        if auto and langs and sum(c < 0.5 for _, c, _ in raw) >= 0.2 * max(1, len(raw)):
            raw = _guarded(img, level, lc, [])
    else:
        raw = _rapidocr(img)
    out = [{"text": _latin(t), "conf": round(c, 2), "box": (round(ox + bx / scale), round(oy + by / scale),
                                                     round(bw / scale), round(bh / scale))}
           for t, c, (bx, by, bw, bh) in raw if t.strip()]
    return order(out)


def rows(lines):
    """Cluster lines into visual rows (vertical overlap > half the smaller height), each left to right."""
    out = []  # [top, bottom, [lines]] of each row's first line
    for l in sorted(lines, key=lambda l: l["box"][1]):
        y, h = l["box"][1], l["box"][3]
        if out and min(out[-1][1], y + h) - max(out[-1][0], y) > 0.5 * min(h, out[-1][1] - out[-1][0]):
            out[-1][2].append(l)
        else:
            out.append([y, y + h, [l]])
    return [sorted(r, key=lambda l: l["box"][0]) for _, _, r in out]


def order(lines):
    return [l for r in rows(lines) for l in r]


def text_of(lines):
    """One text line per visual row; cells on the same row joined by two spaces."""
    return "\n".join("  ".join(l["text"] for l in r) for r in rows(lines))
