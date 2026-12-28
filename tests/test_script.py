import unittest, shutil
from unittest.mock import Mock, patch
from tests.test_document import Fake
from kvm.script import run

recipe = """double click 100 100
scroll all the way up, capture all the way down
hit alt f4
hit down
repeat 3x"""


class Recipes(unittest.TestCase):
    def test_invalid(self):
        for s in [
            "hit down; nope",
            "hit down; repeat 21x",
            "hit unknown",
            "capture all",
        ]:
            with self.assertRaises(ValueError):
                run(None, s)

    def test_dry(self):
        self.assertEqual(run(None, recipe, [0, 0, 256, 320], dry_run=True)["passes"], 3)

    @patch("time.sleep")
    def test_capture(self, _):
        k = Fake()
        k.y = 700
        k.click = Mock()
        k.keys = Mock()
        scroll = k.scroll

        def wheel(n):
            scroll(n)
            k.y = max(0, k.y)

        k.scroll = wheel
        result = run(k, recipe, [0, 0, 256, 320])
        for entry in result["steps"]:
            if "document" in entry:
                doc = entry["document"]
                self.addCleanup(shutil.rmtree, doc["directory"])
                self.assertEqual(doc["height"], 2517)
        self.assertEqual(result["status"], "finished")
        self.assertEqual(k.click.call_count, 3)
        k.click.assert_called_with(100, 100, clicks=2)
        self.assertEqual(
            [c.args for c in k.keys.call_args_list],
            [("AltLeft", "F4"), ("ArrowDown",)] * 3,
        )

    @patch("time.sleep")
    def test_stop(self, _):
        k = Fake()
        k.keys = Mock()
        k.scroll = lambda n: setattr(k, "y", 700)
        result = run(k, "capture down; hit alt f4", [0, 0, 256, 320])
        self.addCleanup(shutil.rmtree, result["steps"][0]["document"]["directory"])
        self.assertEqual(result["status"], "stopped")
        k.keys.assert_not_called()
