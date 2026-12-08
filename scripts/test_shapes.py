"""Guard against plausible shape regressions with the same bounding boxes."""
import runpy
import unittest
from pathlib import Path

import numpy as np

study = runpy.run_path(str(Path(__file__).with_name("verify-shapes.py")))
ROOT = study["REFERENCE"]/"light/swiftui"


class ShapeTest(unittest.TestCase):
    def tiles(self, state):
        return study["tiles"](study["read"](ROOT/(state+".png"), 2), "light", state)

    def test_wrong_direction_must_not_pass_even_if_area_matches(self):
        reference = self.tiles("tall")
        trial = reference.copy()
        tile, mask = reference["uneven"]
        trial["uneven"] = (tile[:, ::-1], mask[:, ::-1])
        with self.assertRaises(AssertionError):
            study["compare"](reference, trial, 2, "tall")

    def test_ellipse_and_capsule_are_distinct(self):
        reference = self.tiles("wide")
        trial = dict(reference, ellipse=reference["capsule"])
        with self.assertRaises(AssertionError):
            study["compare"](reference, trial, 2, "wide")

    def test_a_filled_shape_is_not_a_border(self):
        with self.assertRaises(AssertionError):
            study["tiles"](study["read"](ROOT/"wide.png", 2), "light", "border")

    def test_glass_is_required_even_with_the_right_backdrop(self):
        image = study["read"](ROOT/"wide.png", 2)
        image[460:684, 40:330] = image[570, 20]
        with self.assertRaises(AssertionError):
            study["tiles"](image, "light", "wide")

    def test_grid_bound_for_split_pixels(self):
        # A full 2x block, one half-full block and two empty blocks.
        mask = np.zeros((4, 4), dtype=bool)
        mask[:2, :3] = True
        self.assertEqual(study["best_overlap"](mask, 1), .75)
        self.assertEqual(study["best_overlap"](mask, 2), 1.)
