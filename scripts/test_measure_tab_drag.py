"""Movement markers, paired trace clocks and ambiguous contact positions."""
from copy import deepcopy
from pathlib import Path
import runpy
import unittest

import numpy as np


reader = runpy.run_path(str(Path(__file__).with_name("measure-tab-drag.py")))


class TabDragTests(unittest.TestCase):
    def test_marker_uses_the_bar_crop_only_for_the_contact(self):
        for scale in (2, 3):
            rows = np.zeros((3, 300*scale, 3), dtype=np.uint8)
            rows[0, (35+15*6)*scale] = [0, 255, 255]
            rows[1, 20*scale] = [0, 255, 0]
            rows[2, 42*scale:48*scale] = [255, 0, 255]
            self.assertEqual(reader["marker"](rows, scale, 53), (15, 98))
            rows[1, 20*scale] = [255, 0, 0]
            self.assertIsNone(reader["marker"](rows, scale, 53))

    def test_only_one_delivered_coordinate_may_match_within_one_pixel(self):
        points = [dict(x=x) for x in (45, 46, 48, 48)]
        self.assertEqual(reader["match"](points, 45+1/3, 3), 0)
        self.assertIsNone(reader["match"](points, 45.5, 2))
        self.assertIsNone(reader["match"](points, 48, 3))
        self.assertIsNone(reader["match"](points, 56, 2))

    def test_same_coordinates_but_different_packet_times_are_rejected(self):
        sweeps = [dict(name=name, drag=[dict(x=45, delivered=.5)]) for name in reader["SWEEPS"]]
        before = dict(conditions={}, targets=[], gestures=[{}]*15+sweeps)
        after = deepcopy(before)
        reader["validate"](before, after)
        after["gestures"][-1]["drag"][0]["delivered"] += .001
        with self.assertRaisesRegex(ValueError, "packets"):
            reader["validate"](before, after)


if __name__ == "__main__":
    unittest.main()
