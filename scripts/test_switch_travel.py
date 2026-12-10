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

    def test_midpoint_uncertainty_uses_the_two_adjacent_frames(self):
        run = self.recording
        leg = study["crossing"](run, "out-1", timing=True)
        times = run.times - run.events["out-1"]["ms"]
        i = int(np.argmin(abs(times - leg["crossing_ms"])))
        self.assertGreater(i, 0)
        self.assertAlmostEqual(leg["midpoint_interval_ms"], times[i]-times[i-1], delta=.0051)

    def test_horizontal_reflection_is_distinct_from_flanks_and_interior(self):
        for right, x in [(False, 62), (True, 98)]:
            sample = np.zeros((104, 160, 3), dtype=np.uint8)
            for region, y, offset in [("reflection", 20, 0), ("flanks", 52, -51), ("interior", 52, 0)]:
                other = sample.copy()
                other[y, x + offset] = 255
                diff = study["edge_error"](sample, other, right)
                self.assertGreater(diff.pop("crop"), 0.)
                self.assertGreater(diff.pop(region), 0.)
                self.assertFalse(any(diff.values()))

    def test_each_end_of_the_dark_lens_must_improve(self):
        summary = json.loads((ROOT.parent/"braking"/"summary.json").read_text())
        self.assertFalse(summary["turn_target_met"])
        for side in ("out", "back"):
            row = summary["gpui"]["dark"]["held"][side]
            original = row["reflection"]
            row["reflection"] = summary["previous"]["dark"]["held"][side]["reflection"]
            with self.assertRaises(AssertionError):
                study["check_turns"](summary)
            row["reflection"] = original
        study["check_turns"](summary)


class BrakingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.braking = runpy.run_path(str(Path(__file__).with_name("verify-switch-braking.py")))
        folder = ROOT.parent/"braking"/"paired"/"dark"/"gpui"
        cls.run_data = Recording(folder, "dark", cls.braking["PHASES"])

    def test_late_turn_does_not_count_as_matched_input(self):
        event = self.run_data.events["left-0"]
        posted = event["turn"]
        try:
            event["turn"] = event["ms"]+116
            with self.assertRaises(AssertionError):
                self.braking["inspect"](self.run_data)
        finally:
            event["turn"] = posted

    def test_crossing_before_turning_cannot_commit(self):
        event = self.run_data.events["across"]
        try:
            event["changes"] = 1
            with self.assertRaises(AssertionError):
                self.braking["inspect"](self.run_data)
        finally:
            event["changes"] = 0

    def test_reverse_direction_starts_on_the_other_side(self):
        event = self.run_data.events["right-0"]
        times = self.run_data.times
        i = np.searchsorted(times, event["ms"], side="right")-1
        original = self.run_data.frames[i].copy()
        try:
            self.run_data.frames[i] = self.run_data.at("lift", 395)
            with self.assertRaises(AssertionError):
                self.braking["inspect"](self.run_data)
        finally:
            self.run_data.frames[i] = original
