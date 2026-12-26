"""Known optical bounds and pairing rules for the tab press comparison."""
from copy import deepcopy
from pathlib import Path
import runpy
import unittest

import numpy as np


reader = runpy.run_path(str(Path(__file__).with_name("measure-tab-press.py")))


class TabPressTests(unittest.TestCase):
    def test_native_rim_ignores_plate_and_recovers_overhang_on_either_side(self):
        for scale, height, slot in ((2, 36, 80), (3, 54, 94)):
            targets = [[64+i*slot, 60, slot, height] for i in range(3)]
            width = 3*slot+64
            y, x = np.mgrid[:96*scale, :width*scale]
            x, y = (x+.5)/scale, (y+.5)/scale-48
            radius = height*.6

            def capsule(center, span):
                dx = np.maximum(0, abs(x-center)-span/2+radius)
                return np.hypot(dx, y) < radius

            plate = np.zeros((*x.shape, 3), dtype=np.uint8)
            plate[capsule(width/2, width-46)] = 75
            self.assertIsNone(reader["rim"](plate, scale, targets))
            for center in (64, width/2, width-64):
                pixels = plate.copy()
                pixels[capsule(center, 100)] = 170
                observed = reader["rim"](pixels, scale, targets)
                np.testing.assert_allclose(observed, (32+center, 100), atol=.5/scale)

    def test_replay_must_use_identical_stamps(self):
        probes = [dict(name=name, press=[dict(elapsed=.02, lens=None)]) for name in reader["SWITCHES"]]
        study = dict(conditions=dict(tabPressProbe=True), targets=[], gestures=[{}]*25+probes)
        other = deepcopy(study)
        self.assertEqual(len(list(reader["switches"]([study, other]))), 4)
        other["gestures"][-1]["press"][0]["elapsed"] = .021
        with self.assertRaisesRegex(ValueError, "press clocks"):
            list(reader["switches"]([study, other]))

    def test_mean_absolute_errors_use_only_paired_frames(self):
        rows = [dict(native=(30, 90), before=(27, 95), after=(30, 91)),
                dict(omit="unreadable stamp"),
                dict(native=(40, 92), before=(43, 89), after=(38, 91))]
        self.assertEqual(reader["summary"](rows, ["before", "after"]), dict(
            used=2, total=3, before=dict(centerMAE=3, widthMAE=4), after=dict(centerMAE=1, widthMAE=1)))


if __name__ == "__main__":
    unittest.main()
