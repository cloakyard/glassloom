"""Fail closed if visible frames, input clocks or return poses are mislabeled."""
import json
from pathlib import Path
import runpy
import unittest

import numpy as np

study = runpy.run_path(str(Path(__file__).with_name("verify-default-sweeps.py")))
grade = study["observations"]


class VisibleSweep(unittest.TestCase):
    def setUp(self):
        records = json.loads((study["HERE"] / "capture.json").read_text())
        self.trace = records["x"]["dark"]["windows"]["metadata"]
        self.sweep = self.trace["sweeps"][0]

    def test_visible_pixels_must_match_the_observed_tag(self):
        read = self.sweep["reads"][-1]
        read[-1] = self.trace["steps"][0]["digest"]
        with self.assertRaises(AssertionError):
            grade(self.trace)

    def test_slow_poll_is_not_an_invented_frame(self):
        result = grade(self.trace)[0]
        tag = next(i for i in range(1, 32) if i not in result["unseen"])
        self.sweep["reads"] = [read for read in self.sweep["reads"]
                               if read[2] != study["BASE"]["tag"](tag)]
        changed = grade(self.trace)[0]
        self.assertEqual(changed["seen"], result["seen"] - 1)
        self.assertIn(tag, changed["unseen"])

    def test_final_read_must_be_independent(self):
        self.sweep["settled"] = self.sweep["reads"][-1][1]
        with self.assertRaises(AssertionError):
            grade(self.trace)

    def test_reordered_input_fails(self):
        self.sweep["commands"].reverse()
        with self.assertRaises(AssertionError):
            grade(self.trace)

    def test_reversed_observations_fail(self):
        self.sweep["reads"].reverse()
        with self.assertRaises(AssertionError):
            grade(self.trace)

    def test_every_color_receives_all_directions(self):
        axes = study["AXES"]
        paths = [study["rotate"](a) for a in axes]
        self.assertEqual(paths[0], ["x", "y", "xy"])
        for color in zip(*paths, strict=True):
            self.assertCountEqual(color, axes)

    def test_pixel_average_preserves_fractional_values_and_channels(self):
        rgb = np.zeros((2, 2, 4, 3), dtype=np.uint8)
        rgb[1, 1, 3] = [255, 17, 0]
        out = study["box"](rgb)
        self.assertEqual(out.shape, (2, 1, 2, 3))
        np.testing.assert_array_equal(out[1, 0, 1], [63.75, 4.25, 0])
        self.assertEqual(out[0].sum(), 0)


if __name__ == "__main__":
    unittest.main()
