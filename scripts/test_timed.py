"""Reject convincing endpoints with the wrong timing, direction or accessibility."""
import json
from pathlib import Path
import runpy
import unittest

import numpy as np

HERE = Path(__file__).resolve().parent
verify = runpy.run_path(str(HERE/"verify-timed.py"))
DATA = HERE.parent/"evidence/interaction/timed"


class TimedChecks(unittest.TestCase):
    def test_direction_stalls_and_early_completion(self):
        times = np.arange(60, 3100, 10)
        position = np.clip((times-500)*.12, 4, 239)
        verify["travel"](times, position, False)
        for t, values in [(times, position[::-1]), (times, np.minimum(239, position*2)),
                          (times, np.full_like(times, 239)), (times[::20], position[::20])]:
            with self.assertRaises(AssertionError):
                verify["travel"](t, values, False)

    def test_fill_must_be_contiguous(self):
        row = np.zeros((240, 3), dtype=int)
        row[:50, 0] = 170
        row[70:100, 0] = 170
        with self.assertRaises(AssertionError):
            verify["width"](row, 1)

    def test_interruption_clears_busy_and_restores_percentage(self):
        for name, field, wrong in [("Sync", "role", "AXBusyIndicator"),
                                   ("Download", "value", 1), ("Capacity", "value", .25)]:
            row = json.loads((DATA/"light/gpui/idle.json").read_text())
            row[name][field] = wrong
            with self.assertRaises(AssertionError):
                verify["nodes"](row, "idle", "gpui", 119)

    def test_stepped_linux_bar_must_expose_its_reading(self):
        row = json.loads((DATA/"linux/dark/wayland-2/input.json").read_text())["samples"]["stepped-2"]["nodes"]
        row["Download"]["value"] = .25
        with self.assertRaises(AssertionError):
            verify["nodes"](row, "stepped", "linux", 119)
