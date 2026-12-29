"""The final closed menu alone does not prove a successful or cancelled switch."""
import json
from pathlib import Path
import runpy
import unittest

grade = runpy.run_path(str(Path(__file__).with_name("check-webkit-menu-focus")))


class MenuSwitchReplay(unittest.TestCase):
    def setUp(self):
        self.model = grade["MODELS"][0]
        path = grade["SAVED"] / "switch" / ("openers-" + self.model + ".json")
        self.report = json.loads(path.read_text())
        self.records = self.report["records"]

    def reject(self):
        with self.assertRaises(ValueError):
            grade["check_switch"](self.report, self.model)

    def test_stale_document(self):
        self.records["Document Rebind"]["events"][-1] = "run View/Lake"
        self.reject()

    def test_tapped_outgoing_row(self):
        self.records["Document Disable"]["events"][3:6] = [
            "pointerdown Apply Edit", "pointerup Apply Edit", "click Apply Edit"]
        self.reject()

    def test_revoked_panel_briefly_opened(self):
        self.records["Closed Hide"]["after"] = self.records["Closed Rebind"]["after"]
        self.reject()

    def test_focus_lost_on_removal(self):
        self.records["Closed Remove"]["final"]["focus"] = "other"
        self.reject()

    def test_covered_adjacent_button(self):
        path = grade["SAVED"] / "adjacent" / (self.model + ".json")
        report = json.loads(path.read_text())
        layout = report["records"]["Closed Hide"]["layout"]
        layout["panel"][1] = layout["view"][1]
        with self.assertRaisesRegex(ValueError, "misplaced menu"):
            grade["check_switch"](report, self.model, adjacent=True)
