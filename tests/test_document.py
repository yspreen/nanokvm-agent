import unittest
from pathlib import Path
from unittest.mock import patch
import tempfile, shutil
import numpy as np
from PIL import Image
from kvm.document import Stitch, align, capture


class Fake:
    synthetic = True
    live = None

    def __init__(self):
        self.src = np.random.default_rng(5).integers(
            0, 255, (2517, 256), dtype=np.uint8
        )
        self.y = 0
        self.n = []

    def screenshot(self):
        return Image.fromarray(self.src[self.y : self.y + 320]).convert("RGB")

    def move(self, *args):
        pass

    def scroll(self, n):
        self.n.append(n)
        self.y = min(self.y + 55 * n, len(self.src) - 320)


class Documents(unittest.TestCase):
    def run_capture(self, k, **kw):
        result = capture(k, (0, 0, 256, 320), **kw)
        self.addCleanup(shutil.rmtree, result["directory"])
        return result

    def test_pixels_and_end(self):
        k = Fake()
        res = self.run_capture(k, output="contact_sheet")
        self.assertEqual(res["status"], "incomplete")
        self.assertEqual(res["reason"], "motion stopped")
        self.assertTrue(Path(res["overview"]).exists())
        self.assertGreater(max(k.n), 1)
        self.assertEqual(k.n[-1], 1)
        data = np.vstack([np.asarray(Image.open(p))[:, :, 0] for p in res["tiles"]])
        np.testing.assert_array_equal(data, k.src)

    def test_recover(self):
        k = Fake()
        doc = Stitch(k.screenshot())
        a = []
        for y in (90, 170, 270, 390):
            k.y = y
            a.append(k.screenshot())
        self.assertEqual(doc.push(a), 390)
        self.assertGreater(doc.recovered, 0)
        np.testing.assert_array_equal(
            np.asarray(next(doc.tiles()))[:, :, 0], k.src[:710]
        )

    def test_gap(self):
        k = Fake()
        k.scroll = lambda n: setattr(k, "y", 650)
        res = self.run_capture(k)
        self.assertEqual(res["height"], 320)
        self.assertEqual(res["reason"], "ambiguous overlap")
        self.assertTrue((Path(res["directory"]) / "unmatched.png").exists())

    def test_repeat(self):
        a = np.tile(Fake().src[:40], (8, 1))
        self.assertIsNone(align(a, np.roll(a, 10, axis=0)))

    def test_limit(self):
        self.assertEqual(
            self.run_capture(Fake(), max_scrolls=1)["reason"], "scroll limit"
        )

    def test_marker(self):
        with patch(
            "kvm.ocr.ocr", return_value=[dict(text="END", box=(0, 100, 100, 15))]
        ):
            self.assertEqual(
                self.run_capture(Fake(), end_text="END")["status"], "end_marker_found"
            )
            self.assertEqual(
                self.run_capture(Fake(), end_text="EN")["status"], "incomplete"
            )

    def test_bounds(self):
        k = Fake()
        with self.assertRaises(ValueError):
            capture(k, (-1, 0, 256, 320))
        self.assertFalse(k.n)

    def test_ocr_failure_preserves_images(self):
        with patch("kvm.ocr.ocr", side_effect=RuntimeError):
            result = self.run_capture(Fake(), end_text="END")
            self.assertEqual(result["status"], "incomplete")
            self.assertEqual(result["ocr_error"], "RuntimeError")
            self.assertTrue(Path(result["tiles"][0]).exists())
