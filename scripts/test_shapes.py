"""Guard against plausible shape regressions with the same bounding boxes."""
import runpy
import unittest
from unittest.mock import patch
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

    def test_windows_path_coverage_improves_the_ellipse_in_both_appearances(self):
        root = study["REFERENCE"]
        for theme in ("light", "dark"):
            def border(folder, scale=1):
                return study["tiles"](study["read"](folder / "border.png", scale), theme, "border")

            native = border(root / theme / "swiftui", 2)
            previous = border(root / "windows/before-path-coverage" / theme)
            current = border(root / "windows" / theme)
            before = study["compare"](native, previous, 1, "border", differences={})
            # Light now meets the unmodified 1× target. Only the dark ellipse
            # may fall short, and it must still improve on four samples.
            gaps = {}
            after = study["compare"](native, current, 1, "border", differences=gaps)
            self.assertGreater(after["ellipse"]["overlap"], before["ellipse"]["overlap"], theme)
            self.assertLessEqual(gaps.keys(), {"border/ellipse"} if theme == "dark" else set())

    def test_a_filled_shape_is_not_a_border(self):
        with self.assertRaises(AssertionError):
            study["tiles"](study["read"](ROOT/"wide.png", 2), "light", "border")

    def test_glass_is_required_even_with_the_right_backdrop(self):
        image = study["read"](ROOT/"wide.png", 2)
        image[460:684, 40:330] = image[570, 20]
        with self.assertRaises(AssertionError):
            study["tiles"](image, "light", "wide")

    def test_circular_glass_cannot_stand_in_for_continuous(self):
        mask = study["read"](ROOT/"mask.png", 2)[:, :, 0] > 127
        reference = study["read"](ROOT/"curves.png", 2)
        old = study["read"](ROOT.parent/"gpui/circular.png", 2, True)
        with self.assertRaisesRegex(AssertionError, "continuous"):
            study["curve_errors"](mask, reference, old, old)

    def test_missing_reference_tile_is_rejected(self):
        reference = study["read"](ROOT/"curves.png", 2)
        mask = study["read"](ROOT/"mask.png", 2)[:, :, 0] > 127
        mask[:224, :348] = False
        with self.assertRaisesRegex(AssertionError, "empty reference mask"):
            study["curve_errors"](mask, reference, reference, reference)

    def test_wrong_backdrop_position_fails_registration(self):
        image = study["read"](ROOT/"shift-1.png", 2)
        study["check_backdrop"](image, -20)
        with self.assertRaises(AssertionError):
            study["check_backdrop"](image, 0)

    def test_moving_background_does_not_excuse_a_frozen_lens(self):
        glass = ROOT.parent/"gpui"
        mask = study["read"](ROOT/"mask.png", 2)[:, :, 0] > 127
        first = study["read"](glass/"shift-0.png", 2, True)

        def freeze(path, scale, metal=False):
            image = study["read"](path, scale, metal)
            if path == glass/"shift-1.png":
                image[50:200, 50:350] = first[50:200, 50:350]
            return image

        measure = study["shift_errors"]
        with patch.dict(measure.__globals__, read=freeze):
            with self.assertRaisesRegex(AssertionError, "lens response"):
                measure(ROOT, glass, mask, 2, True)

    def test_gray_lens_regression_cannot_hide_in_colored_average(self):
        mask = study["read"](ROOT/"mask.png", 2)[:, :, 0] > 127
        reference = study["read"](ROOT/"curves.png", 2)
        old = study["read"](ROOT.parent/"gpui/circular.png", 2, True)
        trial = reference.copy()
        trial[:, :350] = old[:, :350]
        with self.assertRaisesRegex(AssertionError, "panel_gray"):
            study["curve_errors"](mask, reference, old, trial)

    def test_grid_bound_for_split_pixels(self):
        # A full 2x block, one half-full block and two empty blocks.
        mask = np.zeros((4, 4), dtype=bool)
        mask[:2, :3] = True
        self.assertEqual(study["best_overlap"](mask, 1), .75)
        self.assertEqual(study["best_overlap"](mask, 2), 1.)
