"""Ensure a change of shape, missed click or stale lens fails the shared glass check."""
from pathlib import Path
import runpy
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
verify = runpy.run_path(str(HERE / "verify-container-parity.py"))
NATIVE = verify["PAIR"] / "pair/light/swiftui"
WEB = verify["ROOT"] / "verification/container/web"


class SharedGlass(unittest.TestCase):
    def test_action_in_bridge(self):
        record = verify["read"](WEB / "chromium.json")
        ref = verify["read"](NATIVE / "conditions.json")
        verify["accessibility"](record, ref, False)
        record["clicks"][1][1] += 1
        with self.assertRaises(AssertionError):
            verify["accessibility"](record, ref, False)

    def test_stale_shape_on_reversal(self):
        frames = verify["read_rgb"](WEB / "chromium-light.png")
        verify["web_frames"](frames, NATIVE)
        frames[7*128:8*128] = frames[6*128:7*128]
        with self.assertRaises(AssertionError):
            verify["web_frames"](frames, NATIVE)

    def test_missing_join(self):
        frames = verify["read_rgb"](WEB / "chromium-light.png")
        frames[6*128:7*128, 182:202] = frames[0, 0]
        with self.assertRaises(AssertionError):
            verify["web_frames"](frames, NATIVE)
