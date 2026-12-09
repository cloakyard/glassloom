import runpy
import unittest
from pathlib import Path

import numpy as np

study = runpy.run_path(str(Path(__file__).with_name("verify-nested-scroll.py")))


class NestedScrollTests(unittest.TestCase):
    def test_decodes_children_relative_to_a_scrolled_page(self):
        scale = 2
        def colors(lengths):
            return np.repeat(study["SCROLL"]["RGB"][:len(lengths)], np.asarray(lengths)*scale, axis=0)

        # Distinct half-point offsets ensure all three measurements resolve device pixels.
        page = colors(study["PAGE"])[45:45 + 352*scale]
        frame = np.repeat(page[:, None, :], 520*scale, axis=1)
        top = 104*scale - 45
        left = colors(study["COLUMN"])[71:71 + 144*scale]
        right = colors(study["RAIL"])[123:123 + 180*scale]
        frame[top:top+144*scale, 24*scale:204*scale] = left[:, None, :]
        frame[top:top+144*scale, 252*scale:432*scale] = right
        self.assertEqual(study["offsets"](frame, scale), [22.5, 35.5, 61.5])
        frame[120*scale, 320*scale] = [255, 255, 255]
        with self.assertRaisesRegex(AssertionError, "unregistered"):
            study["offsets"](frame, scale)

    def test_horizontal_page_profiles_preserve_three_independent_offsets(self):
        for scale in (1, 2):
            with self.subTest(scale=scale):
                def band(lengths, start, width):
                    palette = study["SCROLL"]["RGB"][:len(lengths)]
                    return np.repeat(palette, np.array(lengths)*scale, axis=0)[start:start + width*scale]

                outer, column, row = (22*scale + scale-1, 35*scale + scale-1, 61*scale + scale-1)
                page = band(study["HORIZONTAL_PAGE"], outer, 520)
                frame = np.repeat(page[None, :, :], 352*scale, axis=0)
                y = 104*scale
                left = 24*scale - outer
                right = 252*scale - outer
                frame[y:y+144*scale, left:left+180*scale] = band(study["COLUMN"], column, 144)[:, None, :]
                frame[y:y+144*scale, right:right+180*scale] = band(study["RAIL"], row, 180)
                expected = [offset/scale for offset in (outer, column, row)]
                strips = study["profile"](frame, scale, "horizontal")
                self.assertEqual(study["from_profile"](strips, scale, "horizontal"), expected)
                strips[100*scale] = [255, 255, 255]
                with self.assertRaisesRegex(AssertionError, "unregistered"):
                    study["from_profile"](strips, scale, "horizontal")

    def test_continuous_diagonal_requires_both_axes_in_one_delivery(self):
        event = dict(stage="diagonal", dx=7, dy=3, delivered=[[100, 163, 7.004, 3]])
        check = study["check_continuous_event"]
        check(event, 100, 7, 3)
        for delivered in ([], [[100, 163, 7, 0], [100, 163, 0, 3]], [[100, 163, 7, 0]]):
            with self.subTest(delivered=delivered), self.assertRaises(AssertionError):
                check({**event, "delivered": delivered}, 100, 7, 3)

    def test_optical_comparison_integrates_native_samples_at_one_x(self):
        optics = runpy.run_path(str(Path(__file__).with_name("verify-wheel-diagonals.py")))
        reference = np.zeros((704, 1040, 3), dtype=np.uint8)
        reference[::2, ::2] = 100
        candidate = np.full((352, 520, 3), 25, dtype=np.uint8)
        self.assertEqual(optics["lens_error"](reference, candidate, 1), {"interior": 0, "rim": 0})
        candidate[143, 76:120] = 225
        changed = optics["lens_error"](reference, candidate, 1)
        self.assertEqual(changed["interior"], 0)
        self.assertGreater(changed["rim"], 0)

    def test_uniform_sample_cannot_identify_an_offset(self):
        strip = np.tile(study["SCROLL"]["RGB"][0], (20, 1))
        with self.assertRaisesRegex(AssertionError, "ambiguous"):
            study["register"](strip, [80], 1)
