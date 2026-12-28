"""Reject a clipped or stale Search editor even when the keyboard submitted successfully."""
import json
from pathlib import Path
import runpy
import unittest

grade = runpy.run_path(str(Path(__file__).with_name("check-webkit-search-scale")))


class SearchScaleTests(unittest.TestCase):
    def setUp(self):
        self.model = "iPad-A16"
        self.report = json.loads((grade["ARCHIVE"] / (self.model + ".json")).read_text())
        self.trial = self.report["records"]["current"]
        self.frames = self.report["frames"][1]

    def reject(self):
        with self.assertRaises(ValueError):
            grade["verify"](self.report, self.model)

    def test_reject_transient_overlap(self):
        self.trial["inputs"][1]["field"][1] += 24
        self.reject()

    def test_require_all_typed_characters(self):
        self.trial["inputs"].pop(2)
        self.reject()

    def test_require_webgl(self):
        self.trial["inputs"][0]["live"] = False
        self.reject()

    def test_require_actual_field_tap(self):
        self.trial["touches"][1][0] = "find"
        self.reject()

    def test_check_ax_position(self):
        self.frames["typed"][1] += 10
        self.reject()

    def test_require_software_keyboard(self):
        self.frames["keyboard"][3] = 0
        self.reject()

    def test_check_focus_return(self):
        self.trial["restored"]["focus"] = "term"
        self.reject()
