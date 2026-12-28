"""Fast verified scrolling over the live H.264 stream.

Wheel bursts go over the NanoKVM input websocket. Every decoded frame is tracked so the
offset between two settled frames is known twice: as the sum of frame-to-frame steps and
by matching the settled frames directly. Pixels are only stitched when both agree, or when the
direct match is far stronger than the tracked guess. A failed match first waits for a sharper
frame, then backs off the step for a bigger overlap.

An end is two bursts in a row that move nothing within 1.5x the recent input latency.
(A reverse "control" notch proved unsafe: macOS merges queued wheel events, and a late
control leaks into the next burst as a phantom motion.)
"""
import queue
import time

import cv2
import numpy as np
from PIL import Image

SETTLE = 0.1  # seconds without motion before a frame is trusted (live.VIDEO is clean by then)
TARGET = 0.85  # aimed step as a fraction of the viewport
MARGIN = 64  # minimum verified overlap in pixels
TRACK = 96  # tracking width: 32 px confused look-alike code lines in Windows editors
STILL = 0.4  # mean tracking-image change that still counts as activity: the encoder sharpening after motion, the end of an ease-out
POINTER = 48  # rows above and below the pointer that verify ignores
GAP = 0.008  # seconds between wheel reports: 4 ms moves ~650 px within one 30 fps frame, too close to the tracking limit


def luma(frame, box):
    p = frame.planes[0]
    x0, y0, x1, y1 = box
    return np.frombuffer(p, np.uint8).reshape(-1, p.line_size)[y0:y1, x0:x1]


def small(a, width=256):
    """Squeeze horizontally (keeps vertical precision) and blur away codec noise."""
    a = cv2.resize(a, (min(width, a.shape[1]), a.shape[0]), interpolation=cv2.INTER_AREA)
    return cv2.GaussianBlur(a, (5, 5), 1)


def step(a, b):
    """Signed content shift from frame a to b (positive when scrolling down), None if not unique."""
    if cv2.absdiff(a, b).mean() < STILL:
        return 0
    h = len(a)
    band = h // 3
    best = None
    for tpl, off in ((b[:band], 0), (b[-band:], h - band)):
        if tpl.std() < 4:
            continue
        r = cv2.matchTemplate(a, tpl, cv2.TM_CCOEFF_NORMED).ravel()
        i = int(r.argmax())
        peak = r[i]
        r[max(0, i - 3) : i + 4] = -1
        if peak >= 0.6 and peak - r.max() >= 0.05 and (best is None or peak > best[0]):
            best = peak, i - off
    return best and best[1]


def verify(a, b, d=None, py=None):
    """Directly match settled views: b is a scrolled down by the returned offset, or None.
    Whole overlaps are compared at every offset; the best must clearly beat every other local
    minimum, so look-alike rows (code, file lists) cannot stitch at a neighbouring line. Rows
    around the pointer row py are ignored: Explorer highlights the hovered row, editors draw an
    I-beam. A tracked estimate d may only be overruled by a much stronger match (tracking
    aliases on code blocks that repeat every few lines)."""
    h = len(a)
    if min(a.std(), b.std()) < 4:
        return None
    keep, p = np.ones(h, bool), min(POINTER, h // 10)
    if py is not None:
        keep[max(0, py - p) : max(0, py + p)] = False

    def res(x, y, k):
        m = keep[k:] & keep[: h - k]
        return float(cv2.absdiff(x[k:], y[: h - k]).mean(1)[m if m.sum() >= MARGIN // 2 else slice(None)].mean())

    sa, sb = (cv2.resize(m, (64, h), interpolation=cv2.INTER_AREA) for m in (a, b))
    curve = np.array([np.inf] + [res(sa, sb, k) for k in range(h - MARGIN + 1)] + [np.inf])
    lows = np.flatnonzero((curve[1:-1] <= curve[:-2]) & (curve[1:-1] <= curve[2:]))
    i = int(lows[curve[lows + 1].argmin()])
    others = [k for k in lows if abs(k - i) > 3]
    j = int(min(others, key=lambda k: curve[k + 1])) if others else i
    best, runner_up = res(a, b, i), res(a, b, j) if others else np.inf
    verify.last = dict(expected=d, found=i, residual=round(best, 2), runner_up=round(runner_up, 2), runner_up_at=j)
    strict = 1.5 if d is None or abs(i - d) <= 3 else 3
    return None if i < 1 or runner_up < strict * best + 0.5 else i


class Burst:
    moved = False
    chain = 0  # net tracked shift, None if motion was too fast to track
    ahead = 0  # furthest tracked shift in the burst's direction
    after = None  # (frame, tracking image) once settled


class Scanner:
    def __init__(self, live, box, deadline, pointer=None):
        self.live, self.box, self.deadline = live, box, deadline
        self.h = box[3] - box[1]
        self.center = pointer or ((box[0] + box[2]) // 2, (box[1] + box[3]) // 2)
        self.py = self.center[1] - box[1] if box[1] <= self.center[1] < box[3] else None
        self.latency = []

    def __enter__(self):
        self.live.wheel(0, 0, (1, 1), 0)
        self.q = self.live.subscribe()
        _, _, f = self.q.get(timeout=2)
        self.size = (f.width, f.height)
        self.cur = f, small(luma(f, self.box), TRACK)
        return self

    def __exit__(self, *exc):
        self.live.unsubscribe(self.q)

    def frame(self):
        """(arrival time, KVM capture time, frame, tracking image). Stillness uses capture time,
        so network jitter cannot fake a settled screen."""
        try:
            t, c, f = self.q.get(timeout=1)
        except queue.Empty:
            raise RuntimeError("video stream stalled") from None
        if (f.width, f.height) != self.size:
            raise RuntimeError("resolution changed")
        return t, c, f, small(luma(f, self.box), TRACK)

    def settled(self):
        c0 = None
        while time.monotonic() < self.deadline:
            t, c, f, b = self.frame()
            if c0 is None or cv2.absdiff(self.cur[1], b).mean() > STILL:
                c0 = c
            self.cur = f, b
            if c - c0 >= SETTLE * 1.5:
                return self.cur
        raise TimeoutError("screen never settled")

    def burst(self, n, gap=GAP):
        """Send |n| notches (positive scrolls down) and follow every frame until motion settles,
        or until nothing moved within 1.5x the recent latency."""
        r = Burst()
        sign = 1 if n > 0 else -1
        t0 = time.monotonic()
        self.live.wheel(*self.center, self.size, n, gap)
        sent = time.monotonic()
        # Ending needs two empty waits in a row, so a late burst still shows up during the second.
        # The first bursts on a cold stream are slow, so size the wait from the fastest recent one.
        wait = max(0.3, 1.5 * min(self.latency[-3:] or [0.4]) + 0.15)
        moved = None
        while time.monotonic() < self.deadline:
            t, c, f, b = self.frame()
            d = step(self.cur[1], b)
            if d is None or d * sign < 0:  # against the burst: a look-alike row fooled the tracker
                r.chain = None  # too fast to track: only the burst itself moves that far
                d = sign
            if d:
                if moved is None:
                    self.latency.append(t - t0)
                if r.chain is not None:
                    r.chain += d
                    r.ahead = max(r.ahead, sign * r.chain)
                moved = c
            elif moved and cv2.absdiff(self.cur[1], b).mean() > STILL:
                moved = c  # not trusted until the picture is sharp and still
            self.cur = f, b
            if moved and c - moved >= SETTLE or not moved and t - sent >= wait:
                r.moved, r.after = bool(moved), self.cur
                if r.chain == 0 and r.moved:
                    r.chain = None
                return r
        raise TimeoutError("time limit")

    def top(self, limit=20):
        """Scroll up until two bursts in a row move nothing. Untracked, so it can scroll at full speed."""
        self.settled()
        n, still = 40, 0
        for _ in range(limit):
            r = self.burst(-n, gap=0.004)
            if r.moved:
                still, n = 0, min(80, 2 * n) if r.chain is None or -r.chain > 2 * self.h else 40
            else:
                still, n = still + 1, 4
                if still == 2:
                    return
        raise RuntimeError("top probe limit")

    def down(self, max_steps):
        """Yield the first view, then each newly revealed RGB strip. Sets self.reason when it ends."""
        f, _ = self.settled()
        a = small(luma(f, self.box))
        x0, y0, x1, y1 = self.box
        rgb = lambda f: Image.fromarray(f.to_ndarray(format="rgb24")[y0:y1, x0:x1])
        yield rgb(f)
        n, net, still, total = 2, 0, 0, 0  # calibrate: Windows moves 3 lines per notch, macOS ~10 px
        self.reason = "scroll limit"
        for _ in range(max_steps):
            sign = 1 if net is None or net <= self.h - MARGIN else -1
            r = self.burst(-max(1, n // 2) if sign < 0 else 4 if still else n)
            if not r.moved:
                still += 1
                if still == 2:
                    if net != 0:
                        raise LookupError("stalled with unverified displacement")
                    self.reason = "motion stopped" if total else "no motion"
                    return
                continue
            still = 0
            net = None if r.chain is None else net + r.chain if net is not None else None
            if sign < 0:
                # A reverse burst can return exactly to the last verified view.
                # Reduce the forward step instead of repeating the overshoot.
                n = max(1, n // 2)
                if net == 0:
                    if cv2.absdiff(a, small(luma(r.after[0], self.box))).mean() > STILL:
                        raise LookupError("unverified return after backoff")
                    continue
            if net is None or 0 < net <= self.h - MARGIN:
                for retry in range(5):  # a soft or still-easing frame, then back off a too-long step
                    f = r.after[0]
                    b = small(luma(f, self.box))
                    v = verify(a, b, net, self.py)
                    if v is not None or retry == 4:
                        break
                    if retry:
                        n = max(1, n // 2)
                        r, net, sign = self.burst(-n), None, -1
                    else:
                        r.after = self.settled()
                if v is None:
                    raise LookupError("overlap not confirmed: " + str(getattr(verify, "last", "")))
                yield rgb(f).crop((0, self.h - v, x1 - x0, self.h))
                if r.chain is None and sign > 0:
                    r.ahead = v  # measured directly, so an untracked burst still sizes the next one
                total += 1
                a, net = b, 0
            if sign > 0 and r.ahead:
                n = int(np.clip(round(n * (TARGET * self.h / r.ahead) ** 0.5), 1, 40))
            elif r.chain is None:
                n = max(1, n // 2)
