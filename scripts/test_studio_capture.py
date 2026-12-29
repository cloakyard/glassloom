"""Keep desktop replay coverage strict across screen scales and Mac generations."""
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

import numpy as np

from studio_capture import ClientFrames


def mac_frames(major, backing, **second):
    start = dict(os=f"Version {major}.3.1", scale=backing, keyWindow=True, applicationActive=True)
    return ClientFrames(Path("."), "mac", conditions={"start.png": start, "next.png": dict(start, **second)})


class DesktopCaptureTest(unittest.TestCase):
    def test_title_crop_preserves_native_pixels(self):
        for major, scale, top in [(26, 1, 32), (27, 2, 66)]:
            frames = mac_frames(major, scale)
            raw = np.zeros((top + 10 * scale, 20 * scale, 3), dtype=np.uint8)
            raw[top, 0] = [33, 75, 87]
            with self.subTest(major=major), patch("studio_capture.rgb", return_value=raw):
                pixels = frames.read("start", 20, 10)
                self.assertEqual(pixels[0, 0].tolist(), [33, 75, 87])
                self.assertEqual(pixels.shape, (10 * scale, 20 * scale, 3))
            for cropped in (raw[:-1], raw[:, :-1]):
                with patch("studio_capture.rgb", return_value=cropped), self.assertRaises(AssertionError):
                    frames.read("start", 20, 10)

    def test_reject_inactive_or_rescaled_frames(self):
        for edit in ({"keyWindow": False}, {"applicationActive": False}, {"scale": 1}, {"os": "Version 26.7"}):
            frames = mac_frames(27, 2, **edit)
            with self.subTest(edit=edit), self.assertRaises(AssertionError):
                frames.read("next", 20, 10)

    def test_tools_fill_at_keyboard_stops_in_points(self):
        expected_fill = runpy.run_path(str(Path(__file__).with_name("verify-studio.py")))["expected_fill"]
        for major, widths in [(27, [0, 140, 286]), (26, [0, 131, 272]), (None, [0, 131, 272])]:
            with self.subTest(major=major):
                self.assertEqual([expected_fill(value, major) for value in (0, .5, 1)], widths)
