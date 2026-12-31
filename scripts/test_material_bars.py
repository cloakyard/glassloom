"""Calibration and negative controls for the individual Material stripe grader."""
from pathlib import Path
import runpy
import unittest

import numpy as np

STUDY = runpy.run_path(str(Path(__file__).with_name("verify-material-bars.py")))


def fixture(scale, phase):
    x = np.arange(640 * scale) // scale
    values = np.where(((x + phase) // 8) % 2, 255, 16)
    return np.broadcast_to(values[None, :, None], (480 * scale, 640 * scale, 3)).astype(np.uint8)


class MaterialBars(unittest.TestCase):
    def test_reversing_bars_reverses_sign_and_preserves_both_scales(self):
        for scale in (1, 2):
            for phase, sign in ((0, 1), (8, -1)):
                values = STUDY["local_response"](fixture(scale, phase), scale, phase)
                expected = sign * np.tile([-239, 239], (5, 3))
                np.testing.assert_array_equal(values, expected)

    def test_registration_rejects_one_slipped_column(self):
        frame = fixture(2, 0)
        frame[8, 1100, 1] = 255
        with self.assertRaisesRegex(AssertionError, "bar registration"):
            STUDY["local_response"](frame, 2, 0)

    def test_transition_moves_one_pixel_without_shifting_the_stripes(self):
        colors = [[24, 54, 80], [243, 235, 224], [3, 133, 102], [232, 81, 66]]
        for scale in (1, 2):
            for shifted in (False, True):
                frame = fixture(scale, 8 if shifted else 0)
                for i, (left, right) in enumerate(zip([0, 160, 288, 400], [160, 288, 400, 512])):
                    frame[:, left * scale:right * scale] = colors[i ^ shifted]
                STUDY["measure"](frame, scale, shifted)
                frame[:, 160 * scale] = colors[shifted]
                with self.assertRaisesRegex(AssertionError, "navy/cream registration"):
                    STUDY["measure"](frame, scale, shifted)

    def test_linear_background_and_one_corrupted_bar(self):
        frame = fixture(1, 0)
        frame[8:, 536:600] = np.arange(64)[:, None]
        np.testing.assert_array_equal(STUDY["local_response"](frame, 1, 0), 0)
        frame[40:56, 562:566] += 12
        response = STUDY["local_response"](frame, 1, 0)
        np.testing.assert_array_equal(response[0], [0, -6, 12, -6, 0, 0])
        np.testing.assert_array_equal(response[1:], 0)

    def test_drift_with_constant_width_and_opposite_polarity(self):
        strips = np.zeros((5, 2, 560, 3))
        strips[:, :, 120:] = 255
        expected = np.tile([-0.4, 0, 0.4], (5, 1))
        np.testing.assert_allclose(STUDY["transition"](strips), expected, atol=1e-8)
        strips[:, :, 120:125] = 0
        np.testing.assert_allclose(STUDY["transition"](255 - strips), expected + 5, atol=1e-8)
        with self.assertRaisesRegex(AssertionError, "missing transition"):
            STUDY["transition"](strips * 0)

    def test_report_keeps_local_regression_even_if_average_improves(self):
        previous, current = np.ones((5, 6)), np.zeros((5, 6))
        current[4, 2] = 2
        summary = STUDY["comparison"]([previous], [current])
        self.assertLess(summary["after"], summary["before"])
        self.assertEqual(summary["better"], 29)
        self.assertEqual(summary["worseByThickness"], [0, 0, 0, 0, 1])

    def test_reject_stale_material_after_a_background_swap(self):
        strips = np.zeros((5, 2, 560, 3))
        strips[:, :, :120] = 255
        STUDY["transition"](strips, shifted=True)
        # One stale plate still has the right center and width.
        strips[-1] = 255 - strips[-1]
        with self.assertRaisesRegex(AssertionError, "stale"):
            STUDY["transition"](strips, shifted=True)


if __name__ == "__main__":
    unittest.main()
