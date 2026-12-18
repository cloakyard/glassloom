"""Guard the sign, phase unwrapping and capture checks for the toolbar sweep."""
from pathlib import Path
import runpy
import unittest

import numpy as np
from PIL import Image

from stripe_metrics import displacement_profile

check = runpy.run_path(str(Path(__file__).with_name("verify-calibration-stripes.py")))
profile = check["profile"]
read_grid = check["read_grid"]
study = check["STUDY"]


class StripeTests(unittest.TestCase):
    def test_unwrap_from_interior_despite_different_brightness_and_contrast(self):
        depths = np.linspace(0, 19, 20)
        phase = 2*np.pi*np.arange(16)[:, None]/16
        for side in (-1, 1):
            frames = np.zeros((16, 2, 20, 3))
            frames[:, 0, :, 0] = 128 + 120*np.cos(phase)
            frames[:, 1, :, 0] = 90 + 40*np.cos(phase + side*depths*2*np.pi/32)
            measured = displacement_profile(frames, np.arange(20), 1, 0, side)
            np.testing.assert_allclose(measured, depths[::-1], atol=1e-10)

    def test_every_point_includes_odd_phases_on_both_edges(self):
        data = check["read_strip"](check["EDGE"] / "light.webp", 33)
        native, _, live = data.transpose(1, 0, 2, 3, 4)
        result = check["compare"](native, live)
        # Sampling one point later reverses the measured sign at this depth.
        for side in ("left_delta_pt", "right_delta_pt"):
            self.assertLess(result["even_outer_2pt"][side][1], 0)
            self.assertGreater(result["odd_outer_2pt"][side][1], 0)
            self.assertLess(abs(result["outer_2pt"][side][1]), .35)
        np.testing.assert_allclose(profile(live), profile(live[::-1], reverse=True))
        corrupted = live.copy()
        corrupted[7] = live[6]
        with self.assertRaisesRegex(ValueError, "order"):
            profile(corrupted)

    def test_edited_edges_improve_both_starting_phases(self):
        for theme, runs in check["recorded_edge"]().items():
            base, tuned = runs["default"], runs["tuned"]
            for key in ("outer_2pt", "even_outer_2pt", "odd_outer_2pt"):
                for error in ("mae_pt", "max_pt"):
                    self.assertLess(tuned[key][error], base[key][error], (theme, key))
            for mask in ("face", "rim"):
                for error in ("rgb_mae", "change_mae"):
                    self.assertLess(tuned[mask][error], base[mask][error], (theme, mask))

    def test_phase_requires_contrast_in_both_rows(self):
        for row in (0, 1):
            frames = np.zeros((16, 2, 20, 3))
            frames[:8, row, :, 0] = 255
            with self.assertRaisesRegex(ValueError, "contrast"):
                displacement_profile(frames, np.arange(20), 1, 0, -1)

    def test_increasing_and_decreasing_phases_agree(self):
        frames = read_grid(study / "light.png", "light")
        reverse = frames[(-np.arange(17)) % 16]
        np.testing.assert_allclose(profile(frames), profile(reverse, True))
        with self.assertRaisesRegex(ValueError, "order"):
            profile(reverse)

    def test_reject_wrong_phase_color_symbol_or_return(self):
        frames = read_grid(study / "dark.png", "dark")
        with self.assertRaisesRegex(ValueError, "appearance"):
            read_grid(study / "dark.png", "light")
        corrupted = frames.copy()
        corrupted[3] = frames[2]
        with self.assertRaisesRegex(ValueError, "order"):
            profile(corrupted)
        corrupted = frames.copy()
        corrupted[4, 4, 8, 1] = 0
        with self.assertRaisesRegex(ValueError, "colors"):
            profile(corrupted)
        corrupted = frames.copy()
        corrupted[2, 63, 212] = 0
        with self.assertRaisesRegex(ValueError, "symbols"):
            profile(corrupted)
        corrupted = frames.copy()
        corrupted[-1, 40:56] = 0
        with self.assertRaisesRegex(ValueError, "return"):
            profile(corrupted)

    def test_paused_measurement_rejects_an_altered_recording(self):
        with Image.open(study / "light-fixed.webp") as image:
            tiles = np.array(image).reshape(17, 3, 128, 320, 3)
        check["fixed_comparison"](tiles, "light")
        tiles[5, 1, 64, 70, 0] ^= 1
        with self.assertRaisesRegex(ValueError, "gpui"):
            check["fixed_comparison"](tiles, "light")

    def test_skipped_presentations_do_not_get_interpolated(self):
        runs = check["recorded_comparison"](check["ARCHIVE"] / "scroll", "dark")["periods"]
        self.assertEqual(runs[0]["missing_commands"], [2])
        self.assertNotIn("bend_mae_pt", runs[0])
        self.assertTrue(all("bend_mae_pt" in run for run in runs[1:]))

    def test_bend_and_color_respond_independently(self):
        for theme in ("light", "dark"):
            base, off, faded = [read_grid(study / f"{theme}{suffix}.png", theme)
                                for suffix in ("", "-0", "-saturation")]
            self.assertTrue(np.all(profile(base)[:, 0] > 16))
            self.assertLess(abs(profile(off)).max(), .5)
            self.assertLess(abs(profile(faded) - profile(base)).mean(), .05)
            self.assertGreater(abs(faded.astype(float) - base).mean(), 1.)
