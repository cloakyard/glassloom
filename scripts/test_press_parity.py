"""Make sure a stale edit, stuck thumb or missing keyboard command fails grading."""
from pathlib import Path
import runpy
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
checks = runpy.run_path(str(Path(__file__).with_name("verify-press-parity.py")))
archive = checks["PROOF"] / "web"


class PressParity(unittest.TestCase):
    def setUp(self):
        self.runs = checks["load"](archive / "webkit.json")["runs"]

    def grade(self, key):
        checks["compare"](self.runs[key], archive / "webkit" / key, *key.split("/"))

    def test_original(self):
        self.grade("iPhone/standard/switch-on")
        self.grade("iPad/reduced/button")

    def test_disabled_submission(self):
        self.runs["iPad/reduced/button"]["disabled"]["edits"].append("action")
        with self.assertRaises(AssertionError):
            self.grade("iPad/reduced/button")

    def test_wrong_role(self):
        self.runs["iPhone/standard/switch-on"]["start"]["tree"] = '- checkbox "Depth alerts" [checked]'
        with self.assertRaises(AssertionError):
            self.grade("iPhone/standard/switch-on")

    def test_missing_keyboard_focus(self):
        self.runs["iPad/standard/button"]["commit"]["focus"] = False
        with self.assertRaises(AssertionError):
            self.grade("iPad/standard/button")

    def test_early_toggle(self):
        self.runs["iPhone/standard/switch-off"]["frames"]["dragged"]["checked"] = False
        with self.assertRaises(AssertionError):
            self.grade("iPhone/standard/switch-off")

    def test_stuck_thumb(self):
        self.runs["iPhone/reduced/switch-off"]["frames"]["released"]["center"] = 11
        with self.assertRaises(AssertionError):
            self.grade("iPhone/reduced/switch-off")

    def test_drift_during_reduced_hold(self):
        key = "iPhone/reduced/switch-on"
        self.grade(key)
        self.runs[key]["scaled"][2]["travel"] += 2
        with self.assertRaises(AssertionError):
            self.grade(key)

    def test_stale_scaled_tint(self):
        key = "iPad/reduced/switch-off"
        self.runs[key]["scaled"][1]["on"] = True
        with self.assertRaises(AssertionError):
            self.grade(key)

    def test_solid_instead_of_lens(self):
        with self.assertRaises(AssertionError):
            checks["pixels"](archive/"webkit/iPad/reduced/switch-off/held.png", 2, "switch-off", "held", False)


if __name__ == "__main__":
    unittest.main()
