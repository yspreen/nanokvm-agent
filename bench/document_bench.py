"""Ground truth pixel reconstruction. All fixture generation stays local."""

import numpy as np, cv2, time, json, sys
from PIL import Image
from kvm.document import Stitch, budget


def fixture(i):
    rng = np.random.default_rng(i)
    a = np.full((1920, 320), 248, np.uint8)
    for j in range(0, 1900, 20):
        cv2.putText(
            a,
            str(rng.integers(10**10)) + " " + str(j),
            (8, j + 16),
            0,
            0.48,
            20,
            1,
            cv2.LINE_AA,
        )
    kind = i % 10
    if kind == 1:
        a[320:1120] = 255
    if kind == 2:
        a[:] = np.tile(a[:40], (48, 1))
    if kind == 3:
        a = 255 - a
    if kind == 4:
        a[650:950] = rng.integers(0, 255, (300, 320), dtype=np.uint8)
    if kind == 5:
        a[:, 200:] = a[:, :120]
    return a, rng


def trial(i, a, rng, method, fraction):
    h = 320

    def frame(y):
        p = a[y : y + h].copy()
        if i % 10 == 6 and y > 440:
            p[50:210, 20:290] = 110
        if i % 10 == 7:
            p[:36] = a[:36]
        return Image.fromarray(p)

    doc = Stitch(frame(0), method)
    rate = None
    y = 0
    step = int(rng.integers(17, 110))
    count = 0
    while y < len(a) - h:
        n = budget(h - doc.header, rate, fraction)
        prev = y
        if i % 10 == 8:
            step = int(rng.integers(20, 116))
        y = min(y + step * n, len(a) - h)
        count += 1
        history = [frame(y)]
        if i % 10 in (3, 4, 8) and method != "single":
            history = [frame(p) for p in range(prev + 55, y, 55)] + history
        d = doc.push(history)
        if not d:
            break
        rate = max(d / n, 0.85 * (rate or 0))
    ok = doc.height == len(a) and np.array_equal(
        np.array(next(doc.tiles()))[:, :, 0], a
    )
    return (
        ok,
        not np.array_equal(np.array(next(doc.tiles()))[:, :, 0], a[: doc.height]),
        count,
        doc.recovered,
    )


if __name__ == "__main__":
    stats = {}
    for method, fraction in [
        ("single", 0.52),
        ("verified", 0.52),
        ("verified", 0.68),
        ("verified", 0.74),
        ("verified", 0.90),
        ("flow", 0.68),
    ]:
        start = time.monotonic()
        data = np.array(
            [trial(i, *fixture(i), method, fraction) for i in range(int(sys.argv[1]))]
        )
        stats[f"{method}-{fraction}"] = dict(
            exact=int(data[:, 0].sum()),
            wrong_prefix=int(data[:, 1].sum()),
            median_inputs=float(np.median(data[data[:, 0] > 0, 2])),
            recoveries=int(data[:, 3].sum()),
            seconds=round(time.monotonic() - start, 2),
        )
        print(stats, flush=True)
    print(json.dumps(stats))
