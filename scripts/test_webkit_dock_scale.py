"""Reject stale or misplaced lens captures even when release chose the right destination."""
import json
import runpy
import unittest
from pathlib import Path

grade = runpy.run_path(str(Path(__file__).with_name("check-webkit-dock-scale")))


class DockScaleTests(unittest.TestCase):
    def setUp(self):
        self.model = grade["MODELS"][0]
        self.report = json.loads((grade["ARCHIVE"] / (self.model + ".json")).read_text())
        self.tabs, self.picker = self.report["records"]["current"]["drags"]

    def reject(self):
        with self.assertRaises(ValueError):
            grade["verify"](self.report, self.model)

    def test_held_marker_must_follow_contact(self):
        self.tabs["held"]["marker"][0] += 12
        self.reject()

    def test_regression_requires_two_working_builds(self):
        with self.assertRaises(ValueError):
            grade["verify"](self.report, self.model, regression=True)
        self.report = json.loads((grade["RELEASE"] / (self.model + ".json")).read_text())
        self.reject()
        self.report["records"]["previous"]["drags"][1]["settled"]["marker"][1] += 4
        with self.assertRaises(ValueError):
            grade["verify"](self.report, self.model, regression=True)

    def test_picker_cannot_commit_on_crossing(self):
        self.picker["crossing"]["selected"] = "regular"
        self.reject()

    def test_panel_stays_visible_until_release(self):
        self.tabs["held"]["panels"] = ["c"]
        self.reject()

    def test_opaque_grip_is_not_live_glass(self):
        self.picker["held"]["lens"] = False
        self.reject()

    def test_held_face_must_expand(self):
        self.tabs["held"]["face"] = self.tabs["held"]["marker"]
        self.reject()

    def test_reject_stale_focus(self):
        self.picker["settled"]["focus"] = "clear"
        self.reject()

    def test_reject_duplicate_commit(self):
        self.tabs["changes"].append("saved")
        self.reject()


if __name__ == "__main__":
    unittest.main()
