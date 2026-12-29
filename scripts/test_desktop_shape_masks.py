"""Make stale contours, missing glass and mismatched stripe phases fail independently."""

from pathlib import Path
import runpy
import unittest

import numpy as np

study = runpy.run_path(str(Path(__file__).with_name("verify-desktop-shape-masks.py")))


class DesktopShapeMasks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.target = study["reference"](1)

    def setUp(self):
        self.frames = self.target.astype(np.uint8) * 175

    def check(self, mode="masks"):
        return study["contours"](self.frames, self.target, 1, mode)

    def test_different_flat_fields_have_the_same_coverage(self):
        for scale in (1, 2):
            target = study["reference"](scale)
            for mode, level in [("masks", 87), ("opaque", 255)]:
                result = study["contours"](target.astype(np.uint8)*level, target, scale, mode)
                self.assertEqual(result["comparisons"], 48)
                self.assertEqual(result["transitions"], 18)
                self.assertEqual(min(result["minimumOverlap"].values()), 1.0)

    def test_prior_physical_radii_reject_logical_rtl_insets(self):
        prior = study["ARCHIVE"] / "hits/prior-rtl"
        for scale in (1, 2):
            target = study["reference"](scale)
            hits = study["containment"](prior, scale)
            with self.subTest(scale=scale), self.assertRaisesRegex(AssertionError, "concentric"):
                study["contours"](hits, target, scale, "hits")

    def test_hit_ownership_tracks_painted_rtl_corners(self):
        hits = self.target.copy()
        hits[1, 1] = hits[2, 1]
        with self.assertRaisesRegex(AssertionError, "hit registration"):
            study["contours"](self.frames, self.target, 1, "masks", hits)

    def test_extreme_ellipse_replaced_by_capsule(self):
        self.frames[3, 0, 74:86, 14:146] = 175
        with self.assertRaisesRegex(AssertionError, "ellipse"):
            self.check()

    def test_unchanged_area_cannot_hide_wrong_direction(self):
        for column, shape in [(1, "uneven"), (2, "concentric")]:
            with self.subTest(shape=shape), self.assertRaisesRegex(AssertionError, shape):
                self.frames = self.target.astype(np.uint8) * 175
                self.frames[1, column] = self.frames[2, column]
                self.check("opaque")

    def test_clipped_oversized_corner(self):
        self.frames[5, 1, 20:34, 54:79] = 175
        with self.assertRaisesRegex(AssertionError, "uneven"):
            self.check()

    def test_small_shift_cannot_hide_in_large_unchanged_face(self):
        # Leave the first 90 changed pixels one step behind. Over 99% of this
        # cell's foreground still matches, but the moving strip is incomplete.
        y, x = np.where(self.frames[11, 1] != self.frames[10, 1])
        self.frames[11, 1, y[:90], x[:90]] = self.frames[10, 1, y[:90], x[:90]]
        with self.assertRaisesRegex(AssertionError, "transition"):
            self.check("opaque")

    def test_interior_loss_and_distant_leak(self):
        for point, message in [(70, "missing interior"), (0, "leaked coverage")]:
            with self.subTest(point=point), self.assertRaisesRegex(AssertionError, message):
                self.frames = self.target.astype(np.uint8) * 175
                self.frames[1, 0, point, point] ^= 175
                self.check()

    def test_restoration_requires_the_same_pixels(self):
        self.frames[-1, 0, 79, 79] -= 1
        with self.assertRaisesRegex(AssertionError, "return frame"):
            self.check()

    def test_mac_separator_exception_requires_all_four_top_lines(self):
        self.frames[::4, :, 0] = 18
        study["contours"](self.frames, self.target, 1, "masks", dark_separator=True)
        for key in ((0, 1, 0, 5), (0, 1, 1, 5)):
            with self.subTest(key=key), self.assertRaisesRegex(AssertionError, "return frame"):
                bad = self.frames.copy()
                bad[key] = 16
                study["contours"](bad, self.target, 1, "masks", dark_separator=True)

    def stripes(self):
        # Deliberately different gains for the three strength rows.
        bars = (np.arange(160) % 32 < 16).astype(np.uint8)
        values = np.array([154, 68, 28, 154], dtype=np.uint8)[:, None, None, None]
        def make(offset):
            raw = np.broadcast_to(values * np.roll(bars, offset), (4, 3, 160, 160)).copy()
            raw[:3] = np.where(self.target[0], raw[:3] + 24, raw[3])
            return raw
        return make(0), make(8)

    def test_correct_center_does_not_excuse_a_square_footprint(self):
        start, end = self.stripes()
        for frame in (start, end):
            frame[1, 0, ~self.target[0, 0]] = 32
        with self.assertRaisesRegex(AssertionError, "stripe footprint"):
            study["response"](start, end, self.target, 1)

    def test_frozen_lens_with_moving_backdrop(self):
        start, end = self.stripes()
        study["response"](start, end, self.target, 1)
        end[2, 0] = start[2, 0]
        with self.assertRaisesRegex(AssertionError, "glass response"):
            study["response"](start, end, self.target, 1)

    def test_stale_edge_with_moving_interiors(self):
        start, end = self.stripes()
        active = self.target[0, 1]
        rim = active & ~study["erode"](active, 2)
        end[1, 1, rim] = start[1, 1, rim]
        with self.assertRaisesRegex(AssertionError, "stale rim"):
            study["response"](start, end, self.target, 1)

    def test_shifted_backdrop_must_match_the_submitted_phase(self):
        start, end = self.stripes()
        end[3] = np.roll(end[3], 1, axis=-1)
        with self.assertRaisesRegex(AssertionError, "stripe phase"):
            study["response"](start, end, self.target, 1)


if __name__ == "__main__":
    unittest.main()
