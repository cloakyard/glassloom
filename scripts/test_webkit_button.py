"""Changes in focus, pressure or activation must not masquerade as lower frame demand."""
import json
from pathlib import Path
import runpy
import unittest

fixture = runpy.run_path(str(Path(__file__).with_name("check-webkit-button")))


class ButtonReplay(unittest.TestCase):
    def setUp(self):
        self.model = fixture["MODELS"][0]
        self.report = json.loads((fixture["SAVED"] / (self.model + ".json")).read_text())
        self.trials = self.report["records"]["Current Standalone"]

    def reject(self):
        with self.assertRaises(ValueError):
            fixture["check"](self.report, self.model, archived=True)

    def test_untrusted_contact(self):
        self.trials[1]["events"][0][2] = False
        self.reject()

    def test_extra_click(self):
        self.trials[1]["events"].append(self.trials[0]["events"][-1])
        self.reject()

    def test_failed_retap(self):
        self.trials[3]["events"].pop()
        self.reject()

    def test_idle_by_losing_tint(self):
        self.trials[1]["held"][4] = 0
        self.reject()

    def test_kept_drawing(self):
        self.trials[1]["held"][-1] = True
        self.reject()

    def test_checked_after_release(self):
        self.trials[1]["sampleTime"] = self.trials[1]["events"][1][4] + 1
        self.reject()

    def test_outside_did_not_reset(self):
        self.trials[2]["lift"] = self.trials[1]["lift"]
        self.reject()

    def test_enlarged_hit_area(self):
        self.trials[1]["held"][0] = 160
        self.reject()
