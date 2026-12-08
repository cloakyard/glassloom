"""Regression checks for selection, coordinates and input after a resize."""
import json
from pathlib import Path
import runpy
import unittest

import numpy as np
from PIL import Image

study = runpy.run_path(str(Path(__file__).with_name("verify-adaptive.py")))
ROOT = study["REFERENCE"]


class AdaptiveTest(unittest.TestCase):
    def frame(self, name):
        with Image.open(ROOT/"light/swiftui"/(name+".png")) as source:
            return np.array(source.convert("RGB"), dtype=np.int16)

    def test_rejected_option_must_not_remain_visible(self):
        image = self.frame("narrow")
        image[100:120, 790:800] = self.frame("exact")[100:120, 790:800]
        with self.assertRaises(AssertionError):
            study["geometry"](image, 2, "narrow", "light")

    def test_coordinates_and_physical_rule_are_checked_independently(self):
        for y in [236, 256, 276, 308]:
            image = self.frame("roomy")
            image[y*2:y*2+2] = np.roll(image[y*2:y*2+2], 1, axis=1)
            with self.subTest(y=y), self.assertRaises(AssertionError):
                study["geometry"](image, 2, "roomy", "light")
        image = self.frame("roomy")
        image[617] = image[616]
        with self.assertRaises(AssertionError):
            study["geometry"](image, 2, "roomy", "light")

    def test_an_extra_hit_must_fail_even_if_pixels_match(self):
        data = json.loads((ROOT/"results.json").read_text())["light"]
        data["gpui"]["hits"].insert(11, "width-wide")
        with self.assertRaises(AssertionError):
            study["compare"](data["swiftui"], data["gpui"], 2)
