import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import av
import numpy as np
from kvm.scan import Scanner


class Recovery(unittest.TestCase):
    def replay(self, steps, seed=0):
        doc = np.random.default_rng(seed).integers(0, 255, (1200, 160), dtype=np.uint8)
        def frame(y):
            rgb = np.repeat(doc[y:y+300, :, None], 3, axis=2)
            return av.VideoFrame.from_ndarray(rgb, format="rgb24").reformat(format="yuv420p")
        scanner = Scanner(None, (0, 0, 160, 300), 0)
        scanner.settled = Mock(return_value=(frame(0), None))
        scanner.burst = Mock(side_effect=[
            SimpleNamespace(moved=bool(delta), chain=delta, ahead=abs(delta), after=(frame(y), None))
            for y, delta in steps])
        out = np.vstack([np.asarray(tile)[:,:,0] for tile in scanner.down(len(steps))])
        self.assertLess(np.abs(out.astype(int)-doc[:len(out)]).mean(), 3)
        return scanner, len(out)

    def test_reverse_stall_cannot_confirm_end(self):
        with self.assertRaises(LookupError):
            self.replay([(300,300),(300,0),(300,0)])

    def test_backoff_returns_to_origin(self):
        scanner, height = self.replay([(300,300),(0,-300),(150,150),(150,0),(150,0)])
        self.assertEqual(scanner.burst.call_args_list[2].args, (1,))
        self.assertEqual(height,450)
        self.assertEqual(scanner.reason,'motion stopped')

    def test_recovery_alone_is_not_progress(self):
        scanner, height = self.replay([(300,300),(0,-300),(0,0),(0,0)])
        self.assertEqual((height,scanner.reason),(300,"no motion"))

    def test_bad_return_cannot_continue(self):
        with self.assertRaises(LookupError):
            self.replay([(300,300),(30,-300),(180,150)])

    def test_cannot_echo_attempted_text(self):
        from kvm.script import parse
        with self.assertRaises(ValueError) as error:
            parse("type private-value")
        self.assertNotIn("private-value", str(error.exception))
        self.assertIn("type_text", str(error.exception))
