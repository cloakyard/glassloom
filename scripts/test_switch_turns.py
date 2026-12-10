"""Check the timing and motion evidence independently of the capture order."""
import runpy
import unittest
from pathlib import Path

from switch_recording import Recording

study = runpy.run_path(str(Path(__file__).with_name("verify-switch-braking.py")))
ROOT = Path(__file__).resolve().parents[1]/"evidence/interaction/switch/stretch"


class TurnStudyTest(unittest.TestCase):
    def test_holdout_is_distinct_and_uses_the_same_number_of_turns(self):
        holdout = study["schedule"](study["HOLDOUT"])
        self.assertEqual(holdout.keys(), study["TURNS"].keys())
        self.assertTrue(set(holdout.values()).isdisjoint(study["DELAYS"]))
        run = Recording(ROOT/"holdout/light/swiftui", "light", study["PHASES"])
        study["inspect"](run, holdout)
        with self.assertRaises(AssertionError):
            study["inspect"](run)

    def test_both_schedules_improve_width_at_each_delay(self):
        for name in ("matched", "holdout"):
            scores = study["compare"](ROOT/name, holdout=name == "holdout")["summary"]
            old, new = scores["previous"], scores["gpui"]
            for delay, row in new["delays"].items():
                self.assertEqual(row["count"], 8)
                self.assertLess(row["span_mae_pt"], old["delays"][delay]["span_mae_pt"])
            self.assertLess(new["all"]["center_mae_pt"], old["all"]["center_mae_pt"])
