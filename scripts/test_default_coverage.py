"""Small counterexamples for the default glass coverage diagnostic."""
from pathlib import Path
import runpy
import unittest

import numpy as np

CHECK = runpy.run_path(str(Path(__file__).with_name("verify-default-coverage.py")))


class DefaultCoverageTest(unittest.TestCase):
    def setUp(self):
        # One physical pixel. The largest reference value lies outside both
        # bands and must not influence the median. G has decreasing coverage.
        self.target = np.array([[[3, 15, 1], [7, 10, 2]],
                                [[5, 11, 4], [255, 255, 255]]], dtype=np.int16)
        self.base = np.full_like(self.target, [6, 8, 2])
        self.control = np.full_like(self.target, [5, 9, 4])
        self.under = np.full_like(self.target, [6, 9, 1])
        self.face = np.full_like(self.target, [9, 6, 3])
        self.masks = dict(rim=np.array([[True, True, False, False]]),
                          outside=np.array([[False, False, True, False]]))

    def bound(self):
        return CHECK["bound"](self.target, self.base, self.control, self.under, self.face, self.masks)

    def test_bound_matches_exhaustive_endpoint_intervals(self):
        result = self.bound()
        pixels = self.target.reshape(-1, 3)
        minimum = min(np.abs(pixels[:3] - (r, g, b)).sum()
                      for r in range(6, 10) for g in range(6, 10) for b in range(1, 4))
        self.assertEqual(result["minimumCombined"], minimum)
        self.assertEqual(result["lowerBoundInner"], minimum - abs(pixels[2] - self.base[0, 0]).sum())
        self.assertEqual(result["innerChannels"], 6)
        self.assertEqual(result["circularInner"], abs(pixels[:2] - self.control[0, 0]).sum())

    def test_reject_impossible_baseline(self):
        self.base[:, :, 0] = 5
        with self.assertRaisesRegex(AssertionError, "outside"):
            self.bound()

    def test_reject_filtered_endpoint(self):
        self.face[1, 0, 2] = 2
        with self.assertRaisesRegex(AssertionError, "without filtering"):
            self.bound()

    def test_resolve_keeps_pixels_and_channels_separate(self):
        frame = np.zeros((1, 2, 4, 3), dtype=np.int16)
        frame[0, 0, :2, 0] = 255
        frame[0, :, 2:, 1] = 44
        for linear, midpoint in ((False, 128), (True, 188)):
            result = CHECK["resolve"](frame, linear)
            self.assertTrue((result[:, :, :2] == [midpoint, 0, 0]).all())
            self.assertTrue((result[:, :, 2:] == [0, 44, 0]).all())
