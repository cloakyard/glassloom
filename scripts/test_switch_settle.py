"""Protect switch release timing from early matches, bad endpoints and idle work."""
import runpy
import unittest
from pathlib import Path

import numpy as np

from switch_recording import Recording

study = runpy.run_path(str(Path(__file__).with_name("verify-switch-settle.py")))
ROOT = Path(__file__).resolve().parents[1]/"evidence/interaction/switch/settle"


class SettlingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.run_data = Recording(ROOT/"light"/"gpui", "light", study["PHASES"])

    def test_a_transient_match_does_not_end_the_animation(self):
        times = np.array([10, 20, 30, 40, 50])
        self.assertEqual(study["stable_ms"](times, np.array([True, False, True, False, False])), 40)
        with self.assertRaises(AssertionError):
            study["stable_ms"](times, np.array([True, False, False, False, True]))

    def test_stale_pixels_fail_even_when_the_binding_is_correct(self):
        run = self.run_data
        event = run.events["click-right"]
        ids = np.flatnonzero((run.times > event["settled"]) & (run.times < event["end"]))
        original = run.frames[ids].copy()
        try:
            # One level is inside the color tolerance but fails exact GPUI output.
            run.frames[ids, 52, 130, 0] ^= 1
            with self.assertRaises(AssertionError):
                study["measure"](run, False)
        finally:
            run.frames[ids] = original

    def test_idle_render_is_detected_even_if_pixels_are_unchanged(self):
        event = self.run_data.events["click-left"]
        event["idleRenders"] += 1
        try:
            with self.assertRaises(AssertionError):
                study["measure"](self.run_data, False)
        finally:
            event["idleRenders"] -= 1

    def test_cancel_must_not_change_the_binding(self):
        event = self.run_data.events["turn-right"]
        event["changes"] += 1
        try:
            with self.assertRaises(AssertionError):
                study["measure"](self.run_data, False)
        finally:
            event["changes"] -= 1

    def test_wrong_pointer_interval_is_rejected(self):
        event = self.run_data.events["early-right"]
        turn = event["turn"]
        try:
            event["turn"] = event["drag"] + 40
            with self.assertRaises(AssertionError):
                study["measure"](self.run_data, False)
        finally:
            event["turn"] = turn
