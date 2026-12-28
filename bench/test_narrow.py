"""Synthetic grounding regressions. No external services."""
import os
import unittest
from unittest.mock import Mock, patch
from PIL import Image
from kvm.ground import cursor, grid, narrowutil, quadrant, tiles


@patch.dict(os.environ, KVM_VARIANT="")
@patch.object(narrowutil.llm, "ask", side_effect=AssertionError("unexpected model call"))
class NarrowTests(unittest.TestCase):
    def setUp(self):
        self.img = Image.new("RGB", (600, 400))
        self.ctx = Mock()

    def test_grid(self, _):
        for style in ("edge", "cell"):
            os.environ["KVM_VARIANT"] = f"levels=1,labels={style}"
            with patch.object(grid, "ask", return_value="F4"):
                r = grid.locate(self.img, "", self.ctx)
                self.assertEqual((r["x"], r["y"], r["box"]), (550, 350, (450, 250, 600, 400)))
            for reply in ("B0", "B5", "none"):
                with patch.object(grid, "ask", return_value=reply):
                    self.assertIsNone(grid.locate(self.img, "", self.ctx)["x"])

    def test_quadrant(self, _):
        self.assertEqual(quadrant.quads((0, 0, 3840, 2160), 0)[3], (1920, 1080, 3840, 2160))
        with patch.object(quadrant, "par", return_value=["no"] * 4), patch.object(quadrant, "ask", return_value="9"):
            self.assertIsNone(quadrant.locate(self.img, "", self.ctx)["x"])

    def test_tiles(self, _):
        os.environ["KVM_VARIANT"] = "cols=2,rows=1,overlap=0"
        for bad in ("yes -1,10 5", "yes 300,20 5", "yes 10,10 5 then no"):
            with patch.object(tiles, "par", return_value=[bad, "yes 299,399 4"]):
                r = tiles.locate(self.img, "", self.ctx)
                self.assertEqual((r["x"], r["y"]), (599, 399))

    def test_cursor(self, _):
        os.environ["KVM_VARIANT"] = "iters=1,calx=40,crop=200"
        self.ctx.kvm.screenshot.return_value = self.img
        with patch.object(cursor.direct, "locate", return_value=dict(x=590, y=200)), patch.object(cursor, "ask", return_value="tip 610,560 target 498,560"):
            r = cursor.locate(self.img, "", self.ctx)
            self.ctx.kvm.move.assert_called_once_with(599, 200)
            self.assertEqual((r["x"], r["y"]), (579, 200))

    def test_point(self, _):
        with patch.object(narrowutil, "ask", side_effect=["1023,1023", "-1,0"]):
            args = self.ctx, self.img, (590, 390, 600, 400), ""
            self.assertEqual(narrowutil.point(*args), (599, 399))
            self.assertIsNone(narrowutil.point(*args))
