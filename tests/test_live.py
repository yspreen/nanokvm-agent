"""A screen read must never show the screen from before the last input."""
import time
import unittest
from fractions import Fraction
from unittest import mock

import anyio
import av
import numpy as np

from kvm import mcp_server
from kvm.client import KVM
from kvm.live import Live


def packets(n):
    """n small H.264 frames, each brighter than the last."""
    enc = av.CodecContext.create("libx264", "w")
    enc.width = enc.height = 64
    enc.pix_fmt, enc.time_base = "yuv420p", Fraction(1, 30)
    enc.options = {"tune": "zerolatency", "preset": "ultrafast"}
    out = []
    for i in range(n):
        f = av.VideoFrame.from_ndarray(np.full((64, 64), 16 + 3 * i, np.uint8), format="gray")
        f = f.reformat(format="yuv420p")
        f.pts = i
        out += [bytes(p) for p in enc.encode(f)]
    return out


class Socket:
    """The KVM's stream: frame i is captured at start + i/30 and arrives delay(i) later."""

    def __init__(self, n, delay):
        self.frames, self.delay, self.i, self.start = packets(n), delay, 0, time.monotonic()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def recv(self, timeout):
        if self.i == len(self.frames):  # display asleep
            time.sleep(timeout / 20)
            raise TimeoutError
        i, self.i = self.i, self.i + 1
        time.sleep(max(0, self.start + i / 30 + self.delay(i) - time.monotonic()))
        return bytes([i == 0]) + int(1e6 * (1000 + i / 30)).to_bytes(8, "little") + self.frames[i]


def stream(n, delay=lambda i: 0.02):
    live = Live("http://kvm/api/mcp", "unused")
    live._connect = lambda path: (Socket(n, delay), {})
    return live


@mock.patch("httpx.Client", mock.MagicMock())
class LiveTest(unittest.TestCase):
    def test_late_frame_from_before_the_input_is_skipped(self):
        # Frames 30-39 are stuck for 300 ms, as measured over the tailnet, and then arrive in a burst.
        sock = Socket(60, lambda i: 0.02 + (max(0, 10 / 30 - (i - 30) / 30) if 30 <= i < 40 else 0))
        live = stream(0)
        live._connect = lambda path: (sock, {})
        self.assertTrue(live.get())
        time.sleep(max(0, sock.start + 1.25 - time.monotonic()))  # the PC shows frame 37 while 30-39 are still stuck
        pressed = time.monotonic()
        at, frame = live.get(pressed)
        self.assertGreater(at, pressed)
        level = np.asarray(frame.to_ndarray(format="gray")).mean()
        captured = sock.start + (level - 16) / 3 / 30  # when the picture we were given was really taken
        self.assertGreater(captured + 0.04, pressed)

    def test_read_does_not_wait_when_a_fresh_frame_is_here(self):
        live = stream(60)
        live.get()
        time.sleep(0.6)
        t = time.monotonic()
        self.assertTrue(live.get(t - 0.2))
        self.assertLess(time.monotonic() - t, 0.02)

    def test_sleeping_display_is_an_error_and_not_an_old_picture(self):
        k = KVM("http://kvm")
        k.live = stream(15)
        k.still = mock.Mock(side_effect=AssertionError("stills can be 30 minutes old"))
        k.screenshot()
        time.sleep(0.8)
        with self.assertRaisesRegex(RuntimeError, "asleep"):
            k.screenshot()


class OrderTest(unittest.TestCase):
    def test_read_waits_for_the_input_before_it(self):
        log = []

        class Fake:
            def click(self, *a, **k):
                time.sleep(0.1)
                log.append("click")

            def screenshot(self):
                log.append("read")
                raise RuntimeError("why it failed")

        async def go():
            async with anyio.create_task_group() as g:
                g.start_soon(mcp_server.mcp.call_tool, "click", {"x": 1, "y": 2})
                await anyio.sleep(0.01)
                with self.assertRaisesRegex(Exception, "why it failed"):
                    await mcp_server.mcp.call_tool("screenshot", {})

        with mock.patch.object(mcp_server, "_k", Fake()):
            anyio.run(go)
        self.assertEqual(log, ["click", "read"])


if __name__ == "__main__":
    unittest.main()
