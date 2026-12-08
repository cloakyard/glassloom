"""Reject transient, reordered and missing switch lifts."""
from pathlib import Path
import runpy
import unittest

import numpy as np

lift = runpy.run_path(str(Path(__file__).with_name("verify-switch-lift.py")))["lift"]


class SwitchLiftTest(unittest.TestCase):
    def setUp(self):
        self.frames = np.full((7, 52, 80, 3), 180, dtype=np.uint8)
        self.frames[:, 25:27, (5, 56)] = 30
        self.frames[:, 25:27, 15:47] = np.array([255, 200, 255, 215, 165, 104, 100])[:, None, None, None]
        self.times = np.array([[20*i, 20*i+8] for i in range(7)])

    def test_first_transient_disappearance_is_not_sustained(self):
        result = lift(self.frames, self.times, 1)
        self.assertEqual(result["core_gone_ms"], [60, 68])
        self.assertEqual(result["halfway_ms"], [80, 88])
        self.assertEqual(result["near_held_ms"], [100, 108])

    def test_same_endpoint_can_hide_missing_motion(self):
        self.frames[:6] = self.frames[0]
        self.assertEqual(lift(self.frames, self.times, 1)["intermediate_samples"], 0)

    def test_missing_rim_and_overlapping_samples_fail(self):
        with self.assertRaises(AssertionError):
            lift(self.frames, self.times[::-1], 1)
        self.frames[-1, 25:27] = 100
        with self.assertRaises(AssertionError):
            lift(self.frames, self.times, 1)

    def test_white_final_thumb_cannot_pass(self):
        self.frames[-1] = self.frames[0]
        with self.assertRaises(AssertionError):
            lift(self.frames, self.times, 1)
