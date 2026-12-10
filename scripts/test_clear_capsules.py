"""Bound the Clear capsule comparison at each size, with an independent native mask."""
import json
from pathlib import Path
import runpy
import unittest

import numpy as np

study = runpy.run_path(str(Path(__file__).with_name("verify-clear-capsules.py")))
root = study["ARCHIVE"]


class ClearCapsuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.native = study["frames"](root/"after/light/swiftui", "swiftui")
        cls.metal = study["frames"](root/"after/light/gpui", "gpui")

    def test_wrong_shape_position_fails(self):
        bad_mask = np.roll(self.native["mask"], 2, axis=1)
        with self.assertRaises(AssertionError):
            list(study["tiles"](bad_mask))

    def test_return_must_restore_clear(self):
        with self.assertRaises(AssertionError):
            study["check_chart"](self.native, {**self.metal, "return": self.metal["regular"]})

    def test_regular_substituted_for_quarter_fails(self):
        with self.assertRaises(AssertionError):
            study["check_chart"](self.native, {**self.metal, "quarter": self.metal["regular"]})

    def test_swapped_nonadjacent_stops_fail(self):
        swapped = {**self.metal, "quarter": self.metal["frosted"], "frosted": self.metal["quarter"]}
        with self.assertRaisesRegex(AssertionError, "quarter"):
            study["check_stops"](self.native, swapped, self.metal)

    def test_original_shader_fails_live_limits(self):
        scores = json.loads((root/"results.json").read_text())["light"]["chart"]["gpui"]
        with self.assertRaisesRegex(AssertionError, "72x32"):
            study["check_live"](scores["before"], scores["after"])
