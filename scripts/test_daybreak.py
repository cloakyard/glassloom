"""Exercise the Daybreak capture verifier against intentional regressions."""

import runpy
import unittest
from pathlib import Path

import numpy as np

SCRIPT = Path(__file__).parent
D = runpy.run_path(str(SCRIPT / "verify-daybreak-guests.py"))
BASE = D["BASE"]
ARCHIVE = D["ARCHIVE"] / "mac/light"


def sample(group, step):
    root = ARCHIVE / group
    row = next(r for r in D["read"](root / "states.json") if r["step"] == step)
    return row, BASE["pixels"](root / row["image"], 2).copy()


class Daybreak(unittest.TestCase):
    def test_cancel_and_clear_during_load(self):
        case = D["plan"]()[1]
        states = dict(D["expected"](case))
        self.assertEqual(states["nil"]["phase"], "Cancelled")
        self.assertEqual(states["nil"]["asset"], "Peaks")
        self.assertEqual(states["loading"]["phase"], "Loading")
        self.assertEqual(states["cleared"]["phase"], "Empty")
        self.assertEqual(states["cleared"], states["late"])
        _, waiting = sample("elastic", "loading")
        with self.assertRaisesRegex(AssertionError, "stale image"):
            D["compare_tones"](waiting, "cleared", None, "light", 2)

    def test_replacement_and_corruption(self):
        _, frame = sample("elastic", "second")
        with self.assertRaisesRegex(AssertionError, "wrong image"):
            D["compare_tones"](frame, "second", "Coast", "light", 2)
        frame[238, 550] = 128
        with self.assertRaisesRegex(AssertionError, "tone pixels"):
            D["compare_tones"](frame, "second", "Peaks", "light", 2)

    def test_motion_and_reduced_return(self):
        _, frame = sample("elastic", "trigger")
        with self.assertRaisesRegex(AssertionError, "travel"):
            D["compare_tones"](frame, "extra", "Peaks", "light", 2)
        _, reduced = sample("elastic", "reduced")
        with self.assertRaisesRegex(AssertionError, "travel"):
            D["compare_tones"](reduced, "settled", "Coast", "light", 2)

    def test_armed_once(self):
        states = dict(D["expected"](D["plan"]()[1]))
        self.assertEqual(states["below"]["requests"] + 1, states["trigger"]["requests"])
        self.assertEqual(states["trigger"], states["repeat"])
        _, frame = sample("elastic", "below")
        with self.assertRaisesRegex(AssertionError, "progress"):
            D["progress"](frame, True, "trigger", 2)
        _, frame = sample("daybreak", "partial")
        frame[14, 3], frame[14, 1350] = frame[14, 1350].copy(), frame[14, 3].copy()
        with self.assertRaisesRegex(AssertionError, "noncontiguous"):
            D["progress"](frame, False, "partial", 2)

    def test_focus_availability_and_bounds(self):
        for label, field, value in [
            ("Dawn", "focused", False),
            ("Refresh", "enabled", True),
            ("Cancel", "enabled", False),
            ("Step", "frame", [0, 0, 64, 28]),
            ("Noon", "label", "Dawn"),
        ]:
            with self.subTest(label=label, field=field):
                row, _ = sample("daybreak", "loading")
                next(p for p in row["ax"] if p["label"] == label)[field] = value
                with self.assertRaises(AssertionError):
                    D["buttons"](row, "mac")

    def test_missing_edge_and_displaced_sun(self):
        _, frame = sample("daybreak", "rising")
        native = D["NATIVE"]
        with self.assertRaises(AssertionError):
            BASE["compare_sky"](np.roll(frame, 4, axis=1), "rising", "light", 2, native)
        frame[:608, -2:] = 0
        with self.assertRaises(AssertionError):
            BASE["compare_sky"](frame, "rising", "light", 2, native)

    def test_phase_or_cubic_discontinuity(self):
        motion = runpy.run_path(str(SCRIPT / "verify-daybreak-motion.py"))
        native = D["read"](D["NATIVE"] / "motion.json")
        values = motion["rows"](["node", motion["STUDY"] / "DaybreakMotion.mjs"])
        for row, col in [(600, 0), (450, 5), (900, 6), (751, 4), (1200, 2)]:
            with self.subTest(row=row, col=col):
                trial = values.copy()
                trial[row, col] += 0.001
                with self.assertRaises(AssertionError):
                    motion["compare"](trial, native)
