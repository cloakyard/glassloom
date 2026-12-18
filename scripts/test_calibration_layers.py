"""Regression checks for matching order, geometry, artwork and native frames."""
from pathlib import Path
import runpy
import unittest

import numpy as np

check = runpy.run_path(str(Path(__file__).with_name("verify-calibration-layers.py")))
study = check["STUDY"]


class LayerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.frames, cls.channels = check["unpack"](study/"light-coffee.webp")
        cls.native = check["reference"]("light")
        cls.artwork = check["rgb"](check["ART"]/"coffee.png")

    def test_skip_unpaired_positions_and_text(self):
        self.assertIsNone(check["anchors"](self.native, "coffee", 16))
        self.assertIsNone(check["anchors"](self.native, "text", 32))
        scores = check["grade"](self.frames, "coffee", "light", self.native, self.channels)
        self.assertEqual([k for k, v in scores.items() if "default" in v], ["0", "32", "64"])
        for profile in (*check["PROFILES"], *check["CHANNELS"]):
            self.assertGreater(scores["0"][profile]["order_correlation"], .5)

    def test_reject_wrong_geometry_background_and_foreground(self):
        frames = self.frames[1, 0].copy()
        check["check_position"](frames, self.artwork, 16, -8)
        with self.assertRaisesRegex(ValueError, "button"):
            check["check_position"](frames, self.artwork, 16, 8)
        with self.assertRaisesRegex(ValueError, "artwork"):
            check["check_position"](frames, self.artwork, 32, -8)
        frames[3, 84, 200, 0] ^= 1
        with self.assertRaisesRegex(ValueError, "sibling"):
            check["check_position"](frames, self.artwork, 16, -8)

    def test_reject_reversed_order_and_duplicate_edits(self):
        views = self.frames[0, 0]
        native = np.stack([self.native["coffee-00-"+n] for n in check["VIEWS"]])
        with self.assertRaisesRegex(ValueError, "order"):
            check["scores"](views[[0, 1, 3, 2]], native)
        repeated = self.channels.copy()
        repeated[0, 0] = views
        with self.assertRaisesRegex(ValueError, "Indistinguishable"):
            check["grade"](self.frames, "coffee", "light", self.native, repeated)

    def test_return_is_checked_independently(self):
        frames = self.frames.copy()
        frames[-1, 0, 0, 70, 125, 0] ^= 1
        with self.assertRaisesRegex(ValueError, "Return"):
            check["grade"](frames, "coffee", "light", self.native)

    def test_reference_must_match_both_paint_orders(self):
        image = check["rgb"](study/"workbench.png")
        display = check["reference"]("dark")
        tiles = check["anchors"](display, "rocket", 32)
        live, _ = check["extract"](image, "dark", tiles)
        check["check_position"](live, check["rgb"](check["ART"]/"rocket.png"), 32, 8)
        with self.assertRaisesRegex(ValueError, "SwiftUI"):
            check["extract"](image, "dark", tiles[::-1])
