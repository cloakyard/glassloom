import runpy
import unittest
from pathlib import Path

import numpy as np

study = runpy.run_path(str(Path(__file__).with_name("verify-scroll-glass.py")))


class ScrollGlassTests(unittest.TestCase):
    def test_subpoint_registration_and_corrupt_profile(self):
        for axis, size in (("h", 1040), ("v", 352)):
            widths = np.asarray(study["AXES"][axis]) * 2
            bands = np.repeat(study["RGB"][:len(widths)], widths, axis=0)
            strip = bands[1:size+1].copy()
            self.assertEqual(study["position"](strip, axis, 2), .5)
            strip[size//2] = [255, 255, 255]
            with self.assertRaisesRegex(AssertionError, "Unregistered"):
                study["position"](strip, axis, 2)

    def test_stale_glass_on_a_moving_background(self):
        anchors = np.arange(5, dtype=np.int16).reshape(5, 1, 1, 1) * 40
        offsets = np.array([0, 20, 40])
        self.assertEqual(study["lens_error"](anchors[:3], anchors, offsets, "regular"), 0.)
        with self.assertRaisesRegex(AssertionError, "stale lens"):
            study["lens_error"](anchors[[0, 0, 2]], anchors, offsets, "regular")

    def test_missing_presentation_and_failed_return(self):
        sweep = study["SWEEP"]
        pts = np.arange(8)
        report = study["sweeps"](sweep[:1]+sweep[2:], pts[1:], pts)
        self.assertEqual(report["missing"], 1)
        self.assertNotIn("median_ms", report)
        with self.assertRaisesRegex(AssertionError, "failed to return"):
            study["sweeps"](sweep[:-1], pts[:-1], pts)
        with self.assertRaisesRegex(AssertionError, "out-of-order"):
            study["sweeps"]([60, 20, 80, 0], pts[:4], pts)
