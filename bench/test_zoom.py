"""Offline only. Run with python -m unittest bench.test_zoom."""
import unittest
from unittest.mock import Mock, patch

from PIL import Image
from kvm.ground import direct, refine, vote, zoomclick, zoomutil


class ZoomTests(unittest.TestCase):
    def test_replies(self):
        img = Image.new("L", (101, 73))
        ctx = Mock()
        for reply in ("-12,34", "1280,0", "1,2,3,4", "12,34 then none", "0,926"):
            ctx.ask.return_value = reply
            self.assertIsNone(direct.locate(img, "target", ctx)["x"], reply)
        ctx.ask.return_value = "first 2,3 then `1279,924`"
        self.assertEqual(direct.locate(img, "target", ctx), dict(x=100, y=72))

    def test_mapping(self):
        img = Image.new("L", (101, 73))
        ctx = Mock()
        def point(reply, fmt):
            ctx.ask.return_value = reply
            return zoomutil.ask_point(ctx, img, "target", (5, 7, 15, 14), 4, fmt)
        self.assertEqual(point("2,2", "px"), (10, 7 + 14 / 3))
        self.assertEqual(point("1000,1000", "norm"), (14, 13))
        self.assertEqual(point("0,0,4,3", "bbox"), (10, 10.5))
        self.assertIsNone(point("3,0,1,2", "bbox"))
        self.assertEqual(zoomutil.fit_box(5, 5, 3, 3, 10, 10), (4, 4, 7, 7))

    def test_odd_tile(self):
        img = Image.new("L", (101, 73))
        img.putpixel((100, 72), 255)
        ctx = Mock()
        def answer(prompt, images, **kw):
            view, = images
            return f"{view.width-1},{view.height-1}" if view.getpixel((-1, -1)) else "none"
        ctx.ask.side_effect = answer
        out = zoomclick.locate(img, "target", ctx)
        self.assertEqual((out["start"], out["x"], out["y"]), ("tile", 100, 72))

    def test_refine_abstention(self):
        ctx = Mock()
        ctx.ask.side_effect = ["1279,719", "none"]
        out = refine.locate(Image.new("L", (1280, 720)), "target", ctx)
        self.assertEqual(out["trail"], [(1279, 719)] * 2)

    @patch.object(vote, "SHIFT", 50)
    def test_vote(self):
        ctx = Mock()
        ctx.ask.side_effect = lambda prompt, images, **kw: {1280: "0,0", 1456: "0,0", 1600: "1500,1500"}.get(images[0].width, "none")
        out = vote.locate(Image.new("L", (40, 40)), "target", ctx)
        self.assertEqual((out["x"], out["y"]), (0, 0))
