"""Guard the repeated switch comparison against stale or incomplete motion."""
from pathlib import Path
import json
import runpy
import unittest

import numpy as np

from switch_recording import Recording

study = runpy.run_path(str(Path(__file__).with_name("verify-switch-travel.py")))
ROOT = Path(__file__).resolve().parents[1]/"evidence/interaction/switch/travel"


class TravelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.recording = Recording(ROOT/"first"/"light"/"gpui", "light", study["PHASES"])

    def test_a_preview_must_not_commit(self):
        event = self.recording.events["out-1"]
        self.assertEqual(event["changes"], 0)
        try:
            event["changes"] = 1
            with self.assertRaises(AssertionError):
                study["inspect"](self.recording)
        finally:
            event["changes"] = 0

    def test_stationary_replay_is_not_a_crossing(self):
        run = self.recording
        event = run.events["out-1"]
        ids = np.flatnonzero((run.times >= event["ms"]) & (run.times < event["end"]))
        original = run.frames[ids].copy()
        try:
            run.frames[ids] = original[-1]
            with self.assertRaises(AssertionError):
                study["crossing"](run, "out-1")
        finally:
            run.frames[ids] = original

    def test_one_pass_cannot_stand_in_for_the_repeat(self):
        trials = [json.loads((ROOT/"first"/"results.json").read_text())]
        with self.assertRaises(AssertionError):
            study["check_series"](trials, study["summarize"](trials))

    def test_width_regression_in_one_appearance_fails_even_if_average_improves(self):
        trials = [json.loads((ROOT/name/"results.json").read_text()) for name in ("first", "repeat")]
        row = trials[1]["dark"]
        row["gpui"]["span_mae_pt"] = row["previous"]["span_mae_pt"]
        with self.assertRaises(AssertionError):
            study["check_series"](trials, study["summarize"](trials))
