"""Regression cases for moving, stationary and nonnumeric progress."""
import json
from pathlib import Path
import runpy
import unittest

import numpy as np

HERE = Path(__file__).resolve().parent
verify = runpy.run_path(str(HERE/"verify-activity.py"))
DATA = HERE.parent/"evidence/interaction/activity"


class ActivityChecks(unittest.TestCase):
    def test_waiting_has_no_range_or_actions(self):
        for field, wrong in [("max", 1), ("value", .25), ("role", "AXProgressIndicator"),
                             ("actions", ["AXPress"]), ("writable", True)]:
            with self.subTest(field=field):
                nodes = json.loads((DATA/"light/gpui/waiting.json").read_text())
                nodes["Download"][field] = wrong
                with self.assertRaises(AssertionError):
                    verify["check_nodes"](nodes, "waiting", "gpui")

    def test_atspi_cannot_keep_old_value_interface(self):
        for field, wrong in [("interfaces", ["Accessible", "Component", "Value"]),
                             ("busy", False), ("value", 0)]:
            with self.subTest(field=field):
                row = json.loads((DATA/"linux/dark/x11-1/input.json").read_text())["phases"]["restart"]
                row["Sync"][field] = wrong
                with self.assertRaises(AssertionError):
                    verify["check_nodes"](row, "restart", "linux")

    def test_motion_needs_travel_direction_and_sufficient_samples(self):
        t = np.arange(0, 3500, 10)
        line = np.tile(80*np.cos(2*np.pi*t[:, None]/1900), (1, 80))
        wheel = 40*np.cos(2*np.pi*(t[:, None]/800-np.arange(8)/8))
        motion = verify["motion"]
        self.assertEqual(motion(t, line, wheel, True)["barMs"], 1900)
        for time, bar, spokes in [(t, line*0, wheel), (t, line, -wheel[:, ::-1]),
                                  (t, line, wheel*0), (t[::20], line[::20], wheel[::20])]:
            with self.assertRaises(AssertionError):
                motion(time, bar, spokes, True)

    def test_unshifted_score_detects_a_delayed_start(self):
        _, track = verify["mac_run"](DATA/"light/gpui", "light")
        compare = verify["difference"]
        self.assertEqual(compare(track, track), {"bar": 0, "spinner": 0})
        delayed = (track[0]+80, *track[1:])
        self.assertGreater(compare(track, delayed)["spinner"], 2)
