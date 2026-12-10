"""Negative controls for the stack study."""
from copy import deepcopy
import runpy
import unittest
from pathlib import Path

study = runpy.run_path(str(Path(__file__).with_name("verify-stacks.py")))
ROOT = study["REFERENCE"]


class StacksTest(unittest.TestCase):
    def test_fully_covered_top_layer_cannot_disappear(self):
        image = study["read"](ROOT/"light/gpui/wide.png", 2, True)
        image[520:560, 500:540] = image[490, 520]
        with self.assertRaises(AssertionError):
            study["geometry"](image, 2, "light")

    def test_missing_translucent_divider_is_detected(self):
        image = study["read"](ROOT/"dark/gpui/compact.png", 2, True)
        image[538:542, 110:370] = image[536, 110:370]
        with self.assertRaises(AssertionError):
            study["geometry"](image, 2, "dark")

    def test_half_point_rounding_only_allowed_at_one_x(self):
        run = study["inspect"](ROOT/"light/swiftui", 2, "light")
        trial = deepcopy(run)
        box = trial["states"]["compact"]["tiles"]["column-blue"]["bounds"]
        box[0] += .5
        box[2] += .5
        study["compare"](run, trial, 1)
        with self.assertRaises(AssertionError):
            study["compare"](run, trial, 2)
        box[0] += .5
        box[2] += .5
        with self.assertRaises(AssertionError):
            study["compare"](run, trial, 1)
