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

    def test_uniform_sample_cannot_identify_an_offset(self):
        strip = np.tile(study["SCROLL"]["RGB"][0], (20, 1))
        with self.assertRaisesRegex(AssertionError, "ambiguous"):
            study["register"](strip, [80], 1)
