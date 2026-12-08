"""Reject transient, reordered and missing switch lifts."""
import json
from pathlib import Path
import runpy
import unittest

import numpy as np
from PIL import Image

verify = runpy.run_path(str(Path(__file__).with_name("verify-switch-lift.py")))
lift = verify["lift"]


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

    def test_frozen_midpoint_cannot_pass_as_motion(self):
        self.frames[1:5] = self.frames[3]
        self.frames[-2] = self.frames[-1]
        row = lift(self.frames, self.times, 1)
        self.assertGreater(row["intermediate_samples"], 2)
        row.update(verify["handoff_metrics"](self.frames, self.times, 1, self.frames[-1]))
        self.assertEqual(row["intermediate_deciles"], 1)
        with self.assertRaises(AssertionError):
            verify["check_motion"](row)

    def test_faster_shader_requires_disjoint_intervals_on_the_same_adapter(self):
        before = dict(adapter="cpu", first=dict(exact_held_ms=[520, 545]))
        after = dict(adapter="cpu", first=dict(exact_held_ms=[224, 248]))
        self.assertEqual(verify["check_improvement"](after, before), [520, 545])
        with self.assertRaises(AssertionError):
            verify["check_improvement"](dict(after, adapter="gpu"), before)
        after["first"]["exact_held_ms"][1] = 523
        with self.assertRaises(AssertionError):
            verify["check_improvement"](after, before)

    def test_dispatch_must_fit_wholly_inside_submit(self):
        def during(a, b):
            event = dict(dispatch_us=[a, b], sent_ms=1)
            return verify["submission"](["switch submit_us=100..1000"], event, 2000)["during"]

        self.assertTrue(during(200, 600))
        self.assertFalse(during(99, 300))
        self.assertFalse(during(990, 1001))
        with self.assertRaises(AssertionError):
            during(600, 200)

    def test_exact_handoff_includes_the_outer_rim(self):
        self.frames[-2] = self.frames[-1]
        held = self.frames[-1].copy()
        metrics = verify["handoff_metrics"](self.frames, self.times, 1, held)
        self.assertEqual(metrics["exact_held_ms"], [100, 108])
        self.frames[-2, 25, 5, 0] += 1
        with self.assertRaises(AssertionError):
            verify["handoff_metrics"](self.frames, self.times, 1, held)

    def test_startup_turn_requires_reversal_and_the_same_released_image(self):
        folder = verify["REFERENCE"]/"handoff"/"turn"/"light"/"wayland-1"
        data = json.loads((folder/"lift.json").read_text())
        with Image.open(folder/"lift.png") as atlas:
            frames = np.array(atlas).reshape(-1, 52, 80, 3)

        def check():
            verify["startup_turn"](data["turn"], frames, 1, data["visible_ms"][1])

        check()
        frames[4, 25, 20, 0] ^= 1
        with self.assertRaises(AssertionError):
            check()
        frames[4] = frames[-1]
        frames[2] = frames[1]
        with self.assertRaises(AssertionError):
            check()
