"""Reject invalid benchmark pairs even when aggregate times look plausible."""
import json
from pathlib import Path
import runpy
import unittest

scripts = Path(__file__).resolve().parent
grade = runpy.run_path(str(scripts/"verify-regions.py"))["verify"]


class RegionsTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads((scripts.parent/"evidence/performance/regions/first/regions.json").read_text())
        self.trial = self.report["timings"][-1]["trials"][0]

    def test_wrong_pixels(self):
        self.report["checks"][0]["different_channels"] = 1
        with self.assertRaises(AssertionError):
            grade(self.report)

    def test_shifted_copy_with_correct_area(self):
        self.trial["boxes"][0][0] = 0
        with self.assertRaises(AssertionError):
            grade(self.report)

    def test_bad_area(self):
        self.trial["copied"] -= 1
        with self.assertRaises(AssertionError):
            grade(self.report)

    def test_fixed_draw_order(self):
        self.trial["full_first"] = False
        with self.assertRaises(AssertionError):
            grade(self.report)

    def test_slow_measurements_stay_visible(self):
        for row in self.report["timings"][-1]["trials"]:
            row["bounded_us"] = row["full_us"] + 1
        self.assertEqual(grade(self.report)["windows"][-1]["faster_pairs"], 0)
