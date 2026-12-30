"""Check resolution bounds independently of desktop image content."""
from pathlib import Path
import runpy
import unittest

import numpy as np

study = runpy.run_path(str(Path(__file__).with_name("verify.py")))


def compare(change, reference):
    return study["measure"](change, reference, {"all": np.ones(change.shape[:2], dtype=bool)})


class Resolution(unittest.TestCase):
    def test_channels_sign_and_adjoining_pixels(self):
        rgb = np.zeros((2, 4, 3), dtype=np.int16)
        rgb[1, 0] = [0, 1, -255]
        rgb[0, 3] = [220, -49, 0]
        projected = study["projection"](rgb)
        np.testing.assert_array_equal(projected[:, :2], np.broadcast_to(rgb[1, 0], (2, 2, 3)))
        np.testing.assert_array_equal(projected[:, 2:], np.broadcast_to(rgb[0, 3], (2, 2, 3)))

    def test_signed_values_are_wide_enough_for_full_scale(self):
        rgb = np.full((2, 2, 3), 255, dtype=np.int16)
        result = compare(-rgb, rgb)
        self.assertEqual(result["floor"]["all"], 0)
        self.assertEqual(result["excess"]["all"], 12 * (510*4)**2)
        self.assertEqual(result["seen"], -result["energy"])

    def test_subpixel_reversal_can_hide_entirely(self):
        rgb = np.full((2, 2, 3), 1, dtype=np.int16)
        rgb[1] *= -1
        result = compare(np.zeros_like(rgb), rgb)
        self.assertEqual(result["represented"], 0)
        self.assertEqual(result["floor"]["all"], result["energy"])
        self.assertEqual(result["excess"]["all"], 0)

    def test_gain_is_not_a_measure_of_least_squares_fit(self):
        rgb = np.zeros((2, 2, 3), dtype=np.int16)
        rgb[0, 0] = [4, 4, 4]
        cases = [compare(np.full_like(rgb, k), rgb) for k in range(4)]
        self.assertEqual([row["excess"]["all"] for row in cases], [192, 0, 192, 768])
        result = study["summary"](cases)
        self.assertEqual(result["projected"], 0)
        self.assertEqual(result["windows"], 1)  # Only k=3, k=2 is a tie.

    def test_rejects_independent_subpixels_and_unsigned_differences(self):
        rgb = np.ones((2, 2, 3), dtype=np.int16)
        with self.assertRaises(AssertionError):
            compare(rgb, rgb.astype(np.uint8))
        rgb[0, 0, 0] = 0
        with self.assertRaises(AssertionError):
            compare(rgb, rgb)

    def test_translated_contour_bands_are_mutually_exclusive(self):
        mask = np.zeros((40, 40), dtype=bool)
        mask[10:30, 10:30] = True
        bands = study["regions"](mask, np.roll(mask, 1, axis=1))
        self.assertTrue(np.all(sum(bands.values()) == 1))
        self.assertEqual(bands["crossing"].sum(), 40)
        self.assertTrue(bands["body"][20, 15])
        self.assertTrue(bands["inner"][20, 14])
        self.assertTrue(bands["outer"][20, 6])
        self.assertTrue(bands["far"][20, 5])


if __name__ == "__main__":
    unittest.main()
