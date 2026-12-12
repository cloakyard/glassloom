"""Regression checks for measuring a paused switch in the calibration workbench."""
from pathlib import Path
import runpy
import unittest

import numpy as np


check = runpy.run_path(str(Path(__file__).with_name("verify-calibration-motion.py")))
study = check["SWITCH_STUDY"]
measure = check["measure"]


class SwitchCalibrationTests(unittest.TestCase):
    def test_turn_identifies_the_exact_presentations_and_edit(self):
        result = measure(study / "edited.png", "light", "switch")
        self.assertEqual(result["swiftui"]["matching_frames"], [135])
        self.assertEqual(result["gpui"]["matching_frames"], [198])
        self.assertEqual(result["gpui"]["center_delta_pt"], 1.)
        self.assertEqual(result["live"]["feature"], "rim")
        self.assertEqual(result["live"]["width_delta_pt"], 4.)

    def test_reduced_motion_measures_the_white_core(self):
        result = measure(study / "dark-reduced.png", "dark", "reduced-switch")
        self.assertEqual(result["live"]["feature"], "white")
        self.assertEqual(result["live"]["width_pt"], 32.)
        with self.assertRaisesRegex(ValueError, "No exact"):
            measure(study / "dark-reduced.png", "dark", "switch")
        with self.assertRaisesRegex(ValueError, "standard switch"):
            measure(study / "reduced.png", "light", "reduced-switch", held=True)

    def test_held_masks_require_a_settled_lens_and_allow_repeated_presentations(self):
        with self.assertRaisesRegex(ValueError, "settled"):
            measure(study / "light.png", "light", "switch", held=True)
        result = measure(study / "light-held.png", "light", "switch", held=True)
        self.assertGreater(len(result["gpui"]["matching_frames"]), 1)
        self.assertEqual(result["live"]["color_mae_255"]["reflection"], 12.527)

    def test_mid_fade_without_a_complete_feature_is_unmeasurable(self):
        tile = np.zeros((104, 160, 3), dtype=np.uint8)
        for count in (0, 56):
            tile[52, 30:30 + count] = 255
            self.assertEqual(check["switch_section"](tile), {"feature": "unavailable"})


if __name__ == "__main__":
    unittest.main()
