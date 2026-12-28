"""Reject stale or misdirected changes and false 1× seam exceptions."""
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
with patch.object(sys, "path", [str(HERE), *sys.path]):
    suite = runpy.run_path(str(HERE / "check-desktop-gradients.py"))


class DesktopGradients(unittest.TestCase):
    def test_two_unchanged_frames_cannot_establish_an_update(self):
        tile = np.full((8, 8, 3), 120, dtype=np.int16)
        stale = {s: {"ring": tile} for s in ("standard", "shifted")}
        with self.assertRaisesRegex(AssertionError, "stale"):
            suite["delta"](stale, stale, "shifted", "ring")

    def test_updates_have_a_direction(self):
        tile = np.full((8, 8, 3), 120, dtype=np.int16)
        native = {"standard": {"diagonal": tile}, "translucent": {"diagonal": tile + 60}}
        trial = {"standard": {"diagonal": tile}, "translucent": {"diagonal": tile - 60}}
        with self.assertRaisesRegex(AssertionError, "diagonal"):
            suite["delta"](native, trial, "translucent", "diagonal")

    def test_angular_allowance_is_a_ray(self):
        error = np.zeros((224, 320, 3), dtype=np.int16)
        error[112, 180, 0] = 80
        error[112, 158, 0] = 80
        _, pole = suite["seam_distances"](error, "standard", "angular")
        self.assertEqual(int(pole.sum()), 1)
        error[112, 140, 0] = 80
        with self.assertRaisesRegex(AssertionError, "away from the seam"):
            suite["seam_distances"](error, "standard", "angular")

    def test_quiet_report_cannot_hide_an_isolated_wrong_pixel(self):
        # Only one 1× pixel changed, duplicated on the native 2× grid.
        # The original outlier count allows it. Its position must reject it.
        grader = suite["GRADE"]
        root = suite["CAPTURES"]
        native = grader["inspect"](root / "light/swiftui", 2, "light")
        trial = grader["inspect"](root / "linux/light/wayland-1", 1, "light")
        tile = dict(grader["tiles"](trial["shifted"]))["partial"]
        tile[80:82, 220:222] = 0
        grader["compare"](native, trial, 1)
        with self.assertRaisesRegex(AssertionError, "away from the seam"):
            suite["grade"](native, trial, 1)
