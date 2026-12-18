"""Check the group cast separately from face, keyline and paint order."""
from pathlib import Path
import runpy
import unittest

import numpy as np

check = runpy.run_path(str(Path(__file__).with_name("verify-calibration-sweep.py")))
layers, sweep = check["layers"], check["sweep"]


class GroupShadowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        original, cls.live = check["frames"](check["SHADOW"], "light", "coffee", shadow=True)
        cls.base = original[:, 0]

    def test_shadow_leaves_registration_and_faces_unchanged(self):
        paper = sweep["artwork"]("coffee", "light")
        for i, (_, shift, gap) in enumerate(sweep["poses"]()):
            views = self.live[i]
            layers["check_position"](views, paper, shift, gap, shadow=True)
            check["check_shadow"](views, self.base[i], gap)
            for y, x in ((10, 76), (70, 76), (133, 76), (109, 0)):
                corrupted = views.copy()
                corrupted[0, y, x] ^= 1
                with self.assertRaisesRegex(ValueError, "shadow"):
                    check["check_shadow"](corrupted, self.base[i], gap)

    def test_require_a_visible_cast_on_both_groups(self):
        for index in (0, 1):
            views = self.live[0].copy()
            views[index] = self.base[0, index]
            with self.assertRaisesRegex(ValueError, "shadow"):
                check["check_shadow"](views, self.base[0], 8)

    def test_outer_measure_uses_own_backdrop_and_skips_keyline(self):
        native = np.zeros((5, 168, 400, 3), dtype=np.uint8)
        pixels = native + 128
        error = sweep["shadow_error"]
        # The rightmost circle has center (324, 100) and radius 44 px.
        pixels[2, 144, 325] = 0
        pixels[2, 150, 310] = 0
        pixels[2, 164, 325] = 0
        pixels[2, 50, 325] = 0
        self.assertEqual(error(pixels, native, 8), 0)
        pixels[2, 150, 325] = 0
        self.assertGreater(error(pixels, native, 8), 0)
        pixels[0, 150, 325] = 0
        self.assertEqual(error(pixels, native, 8), 0)

    def test_window_reproduces_the_saved_shadow_crops(self):
        window = layers["rgb"](check["SHADOW"] / "workbench.png")
        references = layers["anchors"](layers["reference"]("light"), "coffee", 0)
        views, _ = layers["extract"](window, "light", references)
        np.testing.assert_array_equal(views, self.live[0])
