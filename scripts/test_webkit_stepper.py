"""Guard the simulator comparison against matches on the final value alone."""
import json
from pathlib import Path
import runpy
import unittest

grade = runpy.run_path(str(Path(__file__).with_name("check-webkit-stepper")))


class StepperReplay(unittest.TestCase):
    def setUp(self):
        self.model = grade["MODELS"][0]
        self.report = json.loads((grade["SAVED"] / (self.model + ".json")).read_text())
        self.current = self.report["records"]["Current"]

    def reject(self):
        with self.assertRaises(ValueError):
            grade["check"](self.report, self.model, archived=True)

    def test_same_build(self):
        self.report["packages"]["current"] = self.report["packages"]["previous"]
        self.reject()

    def test_retry_must_exercise_revised_stepper(self):
        with self.assertRaises(ValueError):
            grade["check"](self.report, self.model, archived=True, retry=True)

    def test_missing_reversal(self):
        self.current["touches"][5][-1] = "plus"
        self.reject()

    def test_synthetic_input(self):
        self.current["touches"][4][2] = False
        self.reject()

    def test_late_repeat(self):
        self.current["edits"][15][-1] = self.current["touches"][5][4] + 1
        self.reject()

    def test_lost_event(self):
        del self.current["edits"][8]
        self.reject()

    def test_stuck_highlight(self):
        self.current["released"][2][1] = True
        self.reject()

    def test_redundant_probes(self):
        self.current["released"][1][-1] += 2
        self.reject()
