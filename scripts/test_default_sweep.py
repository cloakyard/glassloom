"""Negative controls for the live Web sweep replay."""
import json
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

study = runpy.run_path(str(Path(__file__).with_name("verify-default-sweep.py")))
folder = study["PROOF"] / "continuous"


class DefaultSweepTest(unittest.TestCase):
    def setUp(self):
        self.trace = json.loads((folder / "chromium-dark-2.json").read_text())
        self.frames = study["read"](folder / "chromium-dark-2.png", 2)

    def test_changed_unsampled_pixel_on_return(self):
        self.trace["samples"][-2]["sha256"] = self.trace["samples"][0]["sha256"]
        with self.assertRaisesRegex(AssertionError, "different pixels"):
            study["check_trace"](self.trace, "chromium", "dark", 2)

    def test_wrong_source_registration_even_when_reversible(self):
        self.frames[[2, -3], 0] = self.frames[3, 0]
        with self.assertRaisesRegex(AssertionError, "incorrect backdrop"):
            study["backdrop"](self.frames)

    def test_motion_below_the_backdrop(self):
        self.frames[[10, -11], -1, 200] += 5
        with self.assertRaisesRegex(AssertionError, "stationary"):
            study["backdrop"](self.frames)

    def test_stalled_lens_between_anchor_frames(self):
        self.frames[[2, -3], 2:7, 100:300] = self.frames[1, 2:7, 100:300]
        grade = study["grade"]
        with patch.dict(grade.__globals__, read=lambda *_: self.frames):
            with self.assertRaisesRegex(AssertionError, "stalled"):
                grade(folder, "chromium", "dark", 2)
