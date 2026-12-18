"""Reject invalid benchmark pairs even when aggregate times look plausible."""
import json
from pathlib import Path
import runpy
import unittest

scripts = Path(__file__).resolve().parent
verifier = runpy.run_path(str(scripts/"verify-regions.py"))
grade = verifier["verify"]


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


class FilteringTests(unittest.TestCase):
    def setUp(self):
        path = scripts.parent/"evidence/performance/mips"
        self.runs = [json.loads((path/name).read_text()) for name in ("first.json", "repeat.json")]

    def compare(self):
        return verifier["compare_mips"](*self.runs, self.runs[0]["adapter"])

    def test_repeated_unnecessary_filtering(self):
        for run in self.runs:
            run["runs"][0]["copied_and_filtered_pixels"][1][1] = 1
        with self.assertRaisesRegex(AssertionError, "Clear"):
            self.compare()

    def test_fast_but_incomplete_repeat(self):
        self.runs[1]["runs"][1]["paired_us"].pop()
        with self.assertRaises(AssertionError):
            self.compare()

    def test_all_pairs_count_even_if_slower(self):
        for run in self.runs:
            run["runs"][2]["paired_us"] = [[10, 20]] * 32
        self.assertEqual(self.compare()[2]["faster_pairs"], 0)


class DirectTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads((scripts.parent/"evidence/performance/direct/first/regions.json").read_text())
        self.trial = self.report["timings"][0]["trials"][0]

    def test_partial_direct_readback(self):
        self.report["checks"][-1]["direct_comparisons"] = 31
        with self.assertRaises(AssertionError):
            grade(self.report, require_direct=True)

    def test_duplicate_mode(self):
        self.trial["order"] = [0, 1, 1]
        with self.assertRaises(AssertionError):
            grade(self.report, require_direct=True)

    def test_missing_time(self):
        self.trial["direct_us"] = 0
        with self.assertRaises(AssertionError):
            grade(self.report, require_direct=True)

    def test_old_format_is_not_direct_evidence(self):
        original = json.loads((scripts.parent/"evidence/performance/regions/first/regions.json").read_text())
        with self.assertRaises(AssertionError):
            grade(original, require_direct=True)


class FinishTests(unittest.TestCase):
    def setUp(self):
        path = scripts.parent/"evidence/interaction/menu/timing/regions/regions.json"
        self.report = json.loads(path.read_text())
        self.row = self.report["ordinary_checks"][1]

    def test_calibrated_pipeline_matches_full(self):
        summary = grade(self.report, require_direct=True)
        self.assertEqual(summary["finish_comparisons"], 36)
        self.assertEqual(summary["ordinary_comparisons"], 180)

    def test_incomplete_calibration_sweep(self):
        self.row["finish_comparisons"] -= 1
        with self.assertRaises(AssertionError):
            grade(self.report)

    def test_unchanged_custom_draws(self):
        self.row["changed_images"] = 11
        with self.assertRaises(AssertionError):
            grade(self.report)
