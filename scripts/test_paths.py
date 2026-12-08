"""Rendering, inherited profiles and hit testing have independent checks."""
from pathlib import Path
import runpy
import unittest

import numpy as np

study = runpy.run_path(str(Path(__file__).with_name("verify-paths.py")))
ROOT = study["REFERENCE"]


class VectorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.native = study["inspect"](ROOT/"light/swiftui", 2, "light")
        cls.gpui = study["inspect"](ROOT/"light/gpui", 2, "light", True)

    def test_identical_profiles_are_not_concentric_evidence(self):
        image = study["read"](ROOT/"light/swiftui/standard.png", 2)
        image[80:336, 400:720] = image[80:336, 48:368]
        with self.assertRaises(AssertionError):
            study["masks"](image, "light", "standard")

    def test_wrong_fill_order_missing_clip_and_painted_hole_fail(self):
        for x, y in [(464, 250), (390, 244), (280, 260)]:
            image = study["read"](ROOT/"light/swiftui/standard.png", 2)
            image[y*2, x*2] = [38, 115, 255] if x > 300 else [31, 204, 128]
            with self.subTest(x=x), self.assertRaises(AssertionError):
                study["masks"](image, "light", "standard")

    def test_stroke_and_hit_regressions_fail_separately(self):
        states, hits = self.gpui
        with self.assertRaises(AssertionError):
            study["compare"](self.native, (states, hits[:-1]), 2)
        shifted = dict(states["standard"], stroke=np.roll(states["standard"]["stroke"], 4, 0))
        with self.assertRaises(AssertionError):
            study["compare"](self.native, (dict(states, standard=shifted), hits), 2)

    def test_best_binary_grid_overlap_uses_whole_blocks(self):
        ref = np.array([[1, 0, 1, 1], [0, 0, 1, 1]], dtype=bool)
        self.assertEqual(study["grid_limit"](ref), 4/5)
