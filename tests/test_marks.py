import os
import unittest
from unittest.mock import Mock, patch

from PIL import Image
from kvm.ground import elements, ocr_pick, ocr_text, som


class Marks(unittest.TestCase):
    def setUp(self):
        self.img = Image.new("RGB", (101, 81))
        self.addCleanup(elements._cache.clear)

    def test_answers(self):
        for bad in ("", "none", "7 or 1", "-1", "1.5", "1\nnone", "2"):
            self.assertIsNone(elements.selection_id(bad, 2))
        self.assertEqual(elements.selection_id("y=734\n\n**198**", 199), 198)

    @patch.dict(os.environ, OCRPICK_ICONS="0")
    def test_pick(self):
        ctx = Mock()
        ctx.ask.return_value = "0 is wrong\n1"
        with patch.object(ocr_pick, "texts", return_value=[
            {"text": "one", "box": (0, 0, 10, 10)}, {"text": "two", "box": (20, 0, 10, 10)}
        ]):
            self.assertEqual(ocr_pick.locate(self.img, "two", ctx)["x"], 25)

    @patch.dict(os.environ, SOM_VIEW="quads", SOM_LIST="1", SOM_CAP="10")
    def test_corner(self):
        ctx = Mock()
        ctx.ask.return_value = "pixel 100\n**0**"
        with patch.object(som, "candidates", return_value=[{"box": (100, 80, 1, 1), "text": None}]):
            hit = som.locate(self.img, "corner", ctx)
        self.assertEqual((hit["x"], hit["y"]), (100, 80))
        self.assertEqual(ctx._som_images[-1].size, (51, 41))

    def test_same_line(self):
        pieces = [{"text": "Save", "line": 0, "box": (x, 0, 30, 10)} for x in (0, 60)]
        with patch.object(ocr_text, "texts", return_value=pieces):
            self.assertIsNone(ocr_text.locate(self.img, "Click Save")["x"])
            pieces[1]["text"] = "Changes"
            self.assertEqual(ocr_text.locate(self.img, 'Click "Save Changes"')["x"], 45)

    @patch.object(elements, "ocr", return_value=[])
    def test_cache(self, fake):
        for size in [(80, 100), (80, 100), (100, 80)]:
            elements.texts(Image.new("RGB", size))
        self.assertEqual(fake.call_count, 2)
