"""Detect mismatched phases, drift into the hit gap and broken toolbar input."""
from copy import deepcopy
from pathlib import Path
import runpy
import unittest

grade = runpy.run_path(str(Path(__file__).with_name("verify-toolbar-parity.py")))
read = grade["read"]
capsule = grade["CAPSULE"]


class ToolbarParityTests(unittest.TestCase):
    def setUp(self):
        self.reference = read(capsule / "hit/results.json")["themes"]["light"]["swiftui"]
        self.web = read(grade["PROOF"] / "web.json")
        self.run = self.web["chromium"]["light"]

    def test_previous_gap_rejected(self):
        old = read(grade["PROOF"] / "before.json")
        self.run["hits"] = old["chromium"]["light"]["hits"]
        with self.assertRaises(AssertionError):
            grade["check_run"](self.run, self.reference)

    def test_both_edges_match_at_fractional_placement(self):
        check = grade["check_run"]
        grade["check_run"](self.run, self.reference)
        for index, action in ((10, "Next"), (6, "Previous"), (8, "Next"), (5, "No action")):
            with self.subTest(index=index):
                changed = deepcopy(self.run)
                changed["fractional"][index] = action
                with self.assertRaises(AssertionError):
                    check(changed, self.reference)

    def test_reflow_must_preserve_both_inactive_regions(self):
        for index in (1, 2, 5, 6):
            with self.subTest(index=index):
                changed = deepcopy(self.run)
                changed["joins"]["705"][index] = "Next"
                with self.assertRaises(AssertionError):
                    grade["check_run"](changed, self.reference)

    def test_painted_width_and_click_target_are_independent(self):
        self.run["drag"]["press"]["hit"] = 47
        with self.assertRaises(AssertionError):
            grade["check_run"](self.run, self.reference)

    def test_outside_release_cannot_commit(self):
        self.run["drag"]["cancelled"] = "Lagoon"
        with self.assertRaises(AssertionError):
            grade["check_run"](self.run, self.reference)

    def test_reduced_motion_keeps_tint_without_growth(self):
        self.run["touch"]["390"]["hold"]["width"] = 60
        with self.assertRaises(AssertionError):
            grade["browser"](self.web)

    def test_recomputed_face_error_rejects_stale_summary(self):
        row = read(capsule / "motion/mac/results.json")["themes"]["dark"]
        row["glassloom"]["states"]["press"]["face"] += 20
        with self.assertRaises(AssertionError):
            grade["motion"](row, row["swiftui"], True)

    def test_readback_is_not_a_presentation(self):
        row = read(capsule / "motion/windows/results.json")["themes"]["light"]
        row["glassloom"]["rim_return_ms"] = 100
        with self.assertRaises(AssertionError):
            grade["motion"](row, row["swiftui"], False)


if __name__ == "__main__":
    unittest.main()
