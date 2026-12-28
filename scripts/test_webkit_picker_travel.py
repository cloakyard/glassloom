"""Reject incorrect selection, lens and focus between down, lift and rest."""
import json
from pathlib import Path
import runpy
import unittest

grade = runpy.run_path(str(Path(__file__).with_name("check-webkit-picker-travel")))


class PickerTravel(unittest.TestCase):
    def setUp(self):
        self.model = grade["MODELS"][0]
        self.data = json.loads((grade["ARCHIVE"]/(self.model+".json")).read_text())
        self.row = self.data["records"]["drags"][0]

    def expect_failure(self):
        with self.assertRaises(AssertionError):
            grade["verify"](self.data, self.model)

    def test_commit_before_lift(self):
        self.row["frames"][-1][2] = 2
        self.expect_failure()

    def test_commit_delayed_until_settled(self):
        self.row["held"].update(selected=0, changes=0)
        self.expect_failure()

    def test_lost_focus(self):
        self.row["settled"]["focus"] = -1
        self.expect_failure()

    def test_rigid_motion(self):
        for frame in self.row["frames"]:
            frame[0] = min(frame[0], 104)
        self.expect_failure()

    def test_synthetic_event(self):
        self.row["trusted"] = False
        self.expect_failure()
