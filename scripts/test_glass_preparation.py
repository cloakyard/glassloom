"""Exercise the same checks used by the live and recorded mixed-control replay."""
import copy
import json
from pathlib import Path
import runpy
import unittest


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT/"evidence/interaction/menu/mixed"
study = runpy.run_path(str(ROOT/"scripts/verify-glass-preparation.py"))


class PreparationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.light = json.loads((ARCHIVE/"light/results.json").read_text())

    def setUp(self):
        self.rows = copy.deepcopy(self.light["windows"])

    def grade(self):
        return study["grade"](ARCHIVE/"light", "light", self.rows)

    def test_starts_only_one_worker(self):
        trace = self.rows["x11-1/both"]["trace"]
        trace.insert(1, trace[0])
        with self.assertRaises(AssertionError):
            self.grade()

    def test_reversing_paint_order_keeps_switch_first(self):
        trace = self.rows["x11-1/reverse"]["trace"]
        trace[1], trace[3] = trace[3], trace[1]
        with self.assertRaises(AssertionError):
            self.grade()

    def test_lazy_menu_compile_fails_even_with_correct_pixels(self):
        row = self.rows["x11-1/both"]
        row["trace"] = row["previous"]["trace"]
        with self.assertRaises(AssertionError):
            self.grade()

    def test_no_preparation_for_ineligible_controls(self):
        self.rows["x11-1/excluded"]["trace"] = ["glass-worker launch_us=1"]
        with self.assertRaisesRegex(AssertionError, "unexpected work"):
            self.grade()

    def test_a_missing_baseline_is_not_a_comparison(self):
        del self.rows["x11-1/reverse"]["previous"]
        with self.assertRaises(AssertionError):
            self.grade()

    def test_changed_pixels_cannot_pass_on_timing(self):
        row = self.rows["x11-1/both"]
        row["previous"]["hashes"]["held"] = row["hashes"]["rest"]
        with self.assertRaisesRegex(AssertionError, "settled pixels changed"):
            self.grade()

    def test_slower_runs_are_retained(self):
        self.rows["x11-1/both"]["events"]["menu_ms"] = 10000
        self.assertLess(self.grade()["x11"]["faster"], 4)

    def test_regrades_without_a_preceding_build(self):
        for row in self.rows.values():
            row.pop("previous", None)
        self.assertEqual(self.grade()["wayland"]["pairs"], 0)

    def test_both_appearances(self):
        for theme in ("light", "dark"):
            root = ARCHIVE/theme
            report = json.loads((root/"results.json").read_text())
            self.assertEqual(study["grade"](root, theme, report["windows"]), report["summary"])
