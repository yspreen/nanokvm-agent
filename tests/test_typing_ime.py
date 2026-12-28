import unittest
from unittest.mock import MagicMock, patch
from PIL import Image, ImageDraw
from kvm import typing_ime as ime
from kvm.client import KVM


class TypingTests(unittest.TestCase):
    def test_ascii(self):
        self.assertEqual(set(ime.JIS), set(map(chr, range(32, 127))))
        self.assertEqual(len(set(ime.JIS.values())), 95)
        for modifier, code in ime.JIS.values():
            self.assertIn(modifier, (0, 2))
            self.assertIn(
                code, {*range(4, 40), *range(44, 50), 51, 52, 54, 55, 56, 135, 137}
            )
        self.assertEqual(
            [ime.JIS[c] for c in "-=^~@_|"],
            [(0, 45), (2, 45), (0, 46), (2, 46), (0, 47), (2, 135), (2, 137)],
        )

    def test_refuse_before_input(self):
        live = MagicMock()
        for text, lang in [
            ("", "english"),
            ("x", "auto"),
            ("a\n", "english"),
            ("a\t", "english"),
            ("aあ", "english"),
            ("x", "japanese"),
            ("猫😀", "japanese"),
            ("っ" * 33, "japanese"),
        ]:
            with self.assertRaises(ValueError):
                ime.type_text(live, text, lang)
        live.get.assert_not_called()
        with self.assertRaises(TypeError):
            KVM.type(None, "no language")

    def test_script_runs(self):
        runs, convert = ime.plan("んあコーヒーです", "japanese")
        self.assertFalse(convert)
        self.assertEqual(
            [mode for mode, _ in runs], ["japanese", "katakana", "japanese"]
        )
        self.assertEqual(runs[1][1], [ime.JIS[k] for k in "ko-hi-"])
        self.assertEqual(ime.plan("ガ", "japanese"), ime.plan("ガ", "japanese"))
        self.assertEqual(
            ime.plan("箸", "japanese", "はし"), (ime.plan("はし", "japanese")[0], True)
        )

    def test_indicator(self):
        im = Image.new("L", (1920, 1080), 220)
        self.assertIsNone(ime.detect(im))
        im.paste(10, (1619, 1035, 1621, 1049))
        for name, rows in ime.MASKS.items():
            for y, row in enumerate(rows):
                for x in range(24):
                    im.putpixel((1570 + x, 1032 + y), 10 if row >> x & 1 else 220)
            self.assertEqual(ime.detect(im), name)
        self.assertIsNone(ime.detect(im.resize((1280, 720))))

    def test_neighbouring_icon_is_irrelevant(self):
        # Regression: a PC moving from wired to Wi-Fi must not make type_text refuse.
        wifi = lambda d: [d.arc((1626 - r, 1051 - r, 1626 + r, 1051 + r), 225, 315, 10, 2) for r in (4, 8, 12, 16)]
        wired = lambda d: d.rectangle((1619, 1035, 1621, 1049), 10)
        for icon, network in dict(wired=wired, wifi=wifi, none=lambda d: None).items():
            for name, rows in ime.MASKS.items():
                with self.subTest(icon=icon, mode=name):
                    im = Image.new("L", (1920, 1080), 220)
                    network(ImageDraw.Draw(im))
                    for y, row in enumerate(rows):
                        for x in range(24):
                            if row >> x & 1:
                                im.putpixel((1570 + x, 1032 + y), 10)
                    self.assertEqual(ime.detect(im), name)
                    self.assertIsNone(ime.detect(im.point(lambda v: v * 2 // 5)))  # dimmed desktop
                    ImageDraw.Draw(im).ellipse((1583, 1044, 1595, 1056), 10)
                    self.assertIsNone(ime.detect(im))  # shield badge: password field

    def test_unknown_or_unstable(self):
        live = MagicMock()
        for modes in [[None], ["english", "japanese"]]:
            with (
                patch.object(ime, "detect", side_effect=modes),
                self.assertRaises(RuntimeError),
            ):
                ime.type_text(live, "a", "english")
        live._connect.assert_not_called()

    @patch("kvm.typing_ime.time.sleep")
    def test_switch_and_release(self, sleep):
        live = MagicMock()
        send = live._connect.return_value[0].__enter__.return_value.send
        with (
            patch.object(ime, "mode", side_effect=["japanese", "japanese"]),
            self.assertRaises(RuntimeError),
        ):
            ime.type_text(live, "a", "english")
        self.assertEqual([call.args[0][3] for call in send.call_args_list], [53, 0])
        send.reset_mock()
        with patch.object(ime, "mode", side_effect=["english", "japanese", "japanese"]):
            ime.type_text(live, "箸", "japanese", "はし")
        self.assertEqual(
            [call.args[0][3] for call in send.call_args_list],
            [136, 0, 11, 0, 4, 0, 22, 0, 12, 0, 44, 0],
        )
