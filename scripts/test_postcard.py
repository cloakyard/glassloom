"""Distinguish the current share header from the original Postcard recordings."""
from pathlib import Path
import runpy
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from studio_capture import rgb

study = runpy.run_path(str(Path(__file__).with_name("verify-postcard.py")))
artwork_area = study["artwork_area"]


def sample(scale):
    # Fixed landmarks from the two source crops. Keep the same measured
    # footprint in both cases to isolate artwork selection from geometry.
    tile = np.zeros((68*scale, 68*scale, 3), dtype=np.int16)
    tile[2*scale:66*scale, :64*scale] = (23, 147, 152)
    return tile


class PostcardTests(unittest.TestCase):
    def test_equal_area_does_not_hide_reversed_precedence(self):
        for scale in (1, 2):
            with self.subTest(scale=scale):
                tile = sample(scale)
                self.assertEqual(artwork_area(tile, "image", scale), 64**2)
                with self.assertRaises(AssertionError):
                    artwork_area(tile, "icon", scale)
                tile[54*scale:58*scale, 4*scale:8*scale] = (18, 84, 99)
                self.assertEqual(artwork_area(tile, "icon", scale), 64**2)
                with self.assertRaises(AssertionError):
                    artwork_area(tile, "image", scale)
                with self.assertRaises(AssertionError):
                    artwork_area(tile, "icon", scale, archived=True)

    def test_moved_or_clipped_tile(self):
        tile = sample(2)
        tile[4:10] = 0
        with self.assertRaises(AssertionError):
            artwork_area(tile, "image", 2)
        with self.assertRaises(AssertionError):
            artwork_area(np.roll(sample(2), 4, axis=1), "image", 2)

    def test_archived_icon_is_not_current(self):
        image = rgb(study["ARCHIVE"] / "mac/panel-icon.png")
        tile = image[32+333:32+401, 24:92].astype(np.int16)
        self.assertEqual(artwork_area(tile, "icon", 1, archived=True), 1484)
        with self.assertRaises(AssertionError):
            artwork_area(tile, "icon", 1)


if __name__ == "__main__":
    unittest.main()
