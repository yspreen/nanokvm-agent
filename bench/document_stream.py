"""Replay a genuinely encoded stream through the live ring and capture controller."""

import threading, time, shutil
from fractions import Fraction
import av
from PIL import Image
from kvm.live import Live
from kvm.document import capture
from document_bench import fixture


class Replay:
    after = 0

    def __init__(self, smooth):
        self.live = Live("http://localhost", "unused")
        self.src = fixture(0)[0]
        self.pos = self.target = 0
        self.smooth = smooth
        self.done = False
        self.live.thread = threading.Thread(target=self.produce, daemon=True)
        self.live.thread.start()

    def move(self, *args):
        pass

    def scroll(self, n):
        time.sleep(0.036)
        self.target = min(1600, self.target + 45 * n)
        time.sleep(0.036)

    def screenshot(self):
        return self.live.get(time.monotonic())[1].to_image()

    def produce(self):
        enc = av.CodecContext.create("libx264", "w")
        enc.width = enc.height = 320
        enc.pix_fmt = "yuv420p"
        enc.time_base = Fraction(1, 60)
        enc.options = {"preset": "ultrafast", "tune": "zerolatency", "crf": "20"}
        dec = av.CodecContext.create("h264", "r")
        dec.thread_count = 1
        pending = []
        i = 0
        start = time.monotonic()
        while not self.done:
            self.pos = min(self.target, self.pos + (25 if self.smooth else 320))
            img = Image.fromarray(self.src[self.pos : self.pos + 320]).convert("RGB")
            for packet in enc.encode(av.VideoFrame.from_image(img)):
                for f in dec.decode(packet):
                    pending.append(f)
            if len(pending) > 7:
                f = pending.pop(0)
                with self.live.cv:
                    self.live.at = time.monotonic()
                    self.live.frame = f
                    if self.live._history is not None:
                        self.live._history.append((self.live.at, f))
                    self.live.cv.notify_all()
            i += 1
            time.sleep(max(0, start + i / 60 - time.monotonic()))


for smooth in [False, True]:
    for fraction in [0.68, 0.74]:
        k = Replay(smooth)
        try:
            r = capture(k, (0, 0, 320, 320), fraction=fraction)
            print(
                smooth,
                fraction,
                k.pos,
                r["height"],
                r["reason"],
                r["scrolls"],
                r["capture_seconds"],
                flush=True,
            )
            shutil.rmtree(r["directory"])
        finally:
            k.done = True
            k.live.thread.join()
