"""Check release timing against known clocks and archived SwiftUI pairs."""
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

import numpy as np

scripts = Path(__file__).resolve().parent
with patch.object(sys, "path", [str(scripts), *sys.path]):
    release = runpy.run_path(str(scripts / "verify-slider-release.py"))
archive = scripts.parent / "evidence/interaction/apple-27/slider-pacing"


def example(delay=0, epoch=850):
    return {"events": {"return": {"last": epoch - 21.5},
                       "drop": {"start": epoch, "end": epoch + 400}},
            "frames": [[epoch - 1, 0, 27], [epoch + 48 + delay, 0, 25],
                       [epoch + 91.5 + delay, 0, 22.5], [epoch + 115 + delay, 0, 20],
                       [epoch + 190, 0, 19]]}


class SliderReleaseTests(unittest.TestCase):
    def test_relative_clock_and_actual_crossings(self):
        transition = release["transition"]
        first, _ = transition(example(), "drop")
        later, _ = transition(example(11, 5372), "drop")
        self.assertEqual(first["input_gap_ms"], 21.5)
        self.assertEqual(first["initial_pt"], 27)
        self.assertEqual(first["half_ms"], 91.5)
        self.assertEqual(later["half_ms"], 102.5)
        self.assertEqual(first["interval_ms"], 67)
        self.assertEqual(later["interval_ms"], first["interval_ms"])

    def test_exact_error_includes_a_short_frame_between_sampling_ticks(self):
        reference = np.array([[-5, 180], [0, 0], [20, 20]])
        other = np.array([[-5, 12, 16, 180], [0, -1, 0, 3], [20, 22, 20, 25]])
        expected = {"center_mae_pt": 4 / 180, "width_mae_pt": 8 / 180}
        self.assertEqual(release["profile_mae"](reference, other), expected)

    def test_early_and_late_pairs_do_not_cancel_absolute_error(self):
        pairs = [{"swiftui": example(), "after": example(ms)} for ms in [-8, 8]]
        data = release["summary"](pairs, "drop")["after"]
        self.assertEqual(data["half_signed_ms"], 0)
        self.assertEqual(data["half_mae_ms"], 8)
        self.assertEqual(data["interval_mae_ms"], 0)

    def test_missing_frames_snap_and_crossing_after_observation_window(self):
        for fail, index in [("coverage", -1), ("intermediate", 2), ("crossing", 3)]:
            run = example()
            del run["frames"][index]
            with self.assertRaisesRegex(ValueError, fail):
                release["transition"](run, "drop")

    def test_settled_repress_and_motion_release_are_separate_in_the_archive(self):
        report = release["verify"](paired=archive / "paired", sensitivity=True)
        paired = report["means"]
        continuous = paired["paired/continuous"]
        self.assertGreater(continuous["relift"]["swiftui"]["input_gap_ms"], 490)
        self.assertAlmostEqual(continuous["drop"]["swiftui"]["input_gap_ms"], 21.4, places=1)
        self.assertAlmostEqual(continuous["drop"]["after"]["half_mae_ms"], 18.7, places=1)
        self.assertAlmostEqual(continuous["release"]["after"]["half_mae_ms"], 8.7, places=1)
        rims = report["rim_sensitivity"]["paired/continuous"]["swiftui"]
        self.assertAlmostEqual(rims["10"]["drop"]["half_ms"], 113.0, places=1)
        self.assertAlmostEqual(rims["20"]["drop"]["half_ms"], 106.7, places=1)
        self.assertEqual(set(paired["paired/stepped"]), {"lift", "release"})
        full = release["verify"](continuous=archive / "continuous")["means"]["full/continuous"]
        self.assertAlmostEqual(full["release"]["smooth"]["interval_ms"], 62.9, places=1)
        self.assertAlmostEqual(full["release"]["smooth-double"]["interval_ms"], 59.5, places=1)


if __name__ == "__main__":
    unittest.main()
