"""Per-lens regression controls for compact moving glass."""
from pathlib import Path
import runpy
import unittest

import numpy as np

study = runpy.run_path(str(Path(__file__).with_name("verify-default-motion.py")))
response = study["response"]


class DefaultMotionTest(unittest.TestCase):
    def test_almost_static_passes_the_direction_test_only(self):
        native = np.array([[20, 30, 10], [20, 10, 30]])
        weak = native // 10
        self.assertGreater(weak.mean(0) @ native.mean(0), 0)
        result = response(weak, native)
        self.assertTrue(result["beats_frozen"])
        self.assertFalse(result["closer_to_swiftui"])
        self.assertEqual(result["gain"], .1)

    def test_reversed_pixels_can_have_identical_means(self):
        native = np.array([[200, 0, 0], [0, 200, 0]])
        swapped = native[::-1]
        np.testing.assert_array_equal(swapped.mean(0), native.mean(0))
        self.assertFalse(response(swapped, native)["beats_frozen"])

    def test_overshoot_cannot_pass_on_gain_alone(self):
        native = np.array([[12, -55, 88]])
        metric = response(3 * native, native)
        self.assertTrue(metric["closer_to_swiftui"])
        self.assertFalse(metric["beats_frozen"])

    def test_a_static_reference_cannot_prove_movement(self):
        with self.assertRaisesRegex(AssertionError, "SwiftUI must change"):
            response(np.ones((4, 3)), np.zeros((4, 3)))

    def test_dark_metal_endpoints_with_their_own_swiftui_repeats(self):
        for root, gaps in ((study["ROOT"], 2), (study["REVISION"], 0)):
            regions, expected, _ = study["reference_frames"](root, "dark")
            scores = study["board"](root/"dark/gpui", 2, True, regions, expected)
            failed = list(study["issues"]({"dark": {"Metal": scores}}))
            self.assertEqual(len(failed), gaps)
            for gap in failed:
                self.assertIn("-40 → -20", gap)
