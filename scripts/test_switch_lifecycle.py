"""Regression checks for misleading switch releases and stale presentations."""
import json
from pathlib import Path
import runpy
import unittest

import numpy as np

HERE = Path(__file__).resolve().parent
MAC = runpy.run_path(str(HERE/"verify-switch-lifecycle.py"))
LINUX = runpy.run_path(str(HERE/"verify-switch-drag.py"))
DATA = HERE.parent/"evidence/interaction/switch/lifecycle"


class SwitchTests(unittest.TestCase):
    def setUp(self):
        self.run = MAC["Recording"](DATA/"light/gpui", "light", MAC["PHASES"])

    def test_wrong_side_even_if_binding_is_correct(self):
        event = self.run.events["late-right-release"]
        index = np.searchsorted(self.run.times, event["end"], side="right")-1
        self.run.frames[index] = self.run.at("late-right-off", 710)
        with self.assertRaises(AssertionError):
            MAC["grade"](self.run)

    def test_early_change_and_duplicate_callback(self):
        for name, field in [("disabled-disable", "value"), ("restored-release", "changes")]:
            event = self.run.events[name]
            event[field] += 1
            with self.assertRaises(AssertionError):
                MAC["grade"](self.run)
            event[field] -= 1

    def test_missing_phase(self):
        self.run.events.pop("remount")
        with self.assertRaises(AssertionError):
            MAC["grade"](self.run)

    def test_reenabled_thumb_must_lift(self):
        with self.assertRaises(AssertionError):
            MAC["measure"](self.run.at("restored-disable", 330), True, True)

    def test_linux_state_and_capture_windows(self):
        events = json.loads((DATA/"linux/light/x11-1/drag.json").read_text())["events"]
        for name, field, bad in [("restore-disabled", "click", True), ("still-on", "checked", True),
                                 ("left-1", "endMs", 500), ("remove", "checked", False)]:
            with self.subTest(name=name):
                altered = [dict(row, **{field: bad}) if row["name"] == name else row for row in events]
                with self.assertRaises(AssertionError):
                    LINUX["check_events"](altered)
