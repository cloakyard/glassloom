"""Check registration and ordering at each recorded stop, including the return."""
import json
from pathlib import Path
import runpy
import unittest

import numpy as np

sweep = runpy.run_path(str(Path(__file__).with_name("verify-layer-sweep.py")))
layers = sweep["layers"]


class LayerSweepTests(unittest.TestCase):
    def test_manifest_and_return_geometry(self):
        names = sweep["plan"]()
        self.assertEqual(len(names), 180)
        self.assertEqual(len(set(names)), len(names))
        self.assertEqual(names[-1], "text-128-right-left")
        self.assertEqual(list(sweep["poses"]())[5], (80, 48, 32))

    def test_receipts_require_key_window_and_matching_appearance(self):
        path = layers["ROOT"] / "evidence/interaction/field/dark"
        a, b = [json.loads((path / app / "conditions.json").read_text()) for app in ("swiftui", "gpui")]
        names = [k.removesuffix(".png") for k in b]
        verify = sweep["conditions"]
        verify(a, b, "dark", names)
        with self.assertRaisesRegex(ValueError, "SwiftUI"):
            verify(a, b, "light", names)
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            verify(a, b, "dark", names[:-1])
        b["coffee-00-left.png"]["keyWindow"] = False
        with self.assertRaisesRegex(ValueError, "coffee-00-left"):
            verify(a, b, "dark", names)

    def test_swept_centers_order_and_wrong_background(self):
        scene, theme = "text", "light"
        paper = sweep["artwork"](scene, theme)
        frames, _ = layers["unpack"](layers["STUDY"] / "light-text.webp")
        for pair, (_, shift, gap) in zip(frames, sweep["poses"](), strict=True):
            bare = layers["backdrop"](paper, shift).copy()
            bare[80:88, 196:204] = layers["MARK"]
            a, b = (np.stack([bare, *views]) for views in pair)
            result = sweep["grade"](a, b, paper, shift, gap)
            self.assertGreater(result["order_correlation"], .5)
            with self.assertRaisesRegex(ValueError, "order"):
                sweep["grade"](a, b[[0, 1, 2, 4, 3]], paper, shift, gap)
            with self.assertRaisesRegex(ValueError, "button"):
                sweep["grade"](a, b, paper, shift, -8 if gap == 8 else 8)
            with self.assertRaisesRegex(ValueError, "artwork"):
                sweep["grade"](a, b, paper, shift + 1, gap)

    def test_actual_swiftui_shadow_is_outside_the_alignment_band(self):
        native = layers["reference"]("light")
        a = np.stack([native[f"coffee-00-{name}"] for name in sweep["VIEWS"]])
        paper = sweep["artwork"]("coffee", "light")
        score = sweep["grade"](a, a, paper, 0, 8)
        self.assertLess(score["swiftui_below"]["mean"], 0)
        self.assertEqual(score["order_error"], 0)
        a[2, 0, 0] ^= 1
        with self.assertRaisesRegex(ValueError, "Uncovered"):
            sweep["grade"](a, a, paper, 0, 8)

    def test_reference_marker_is_excluded_only_for_a_matching_tile(self):
        image = np.zeros((1300, 1800, 3), dtype=np.uint8)
        tile = np.zeros((168, 400, 3), dtype=np.uint8)
        tile[80:88, 196:204] = layers["MARK"]
        for x in (288, 808):
            for y in (300, 600, 900):
                image[y-84:y+84, x-200:x+200] = tile
        _, positions = layers["extract"](image, "dark", [tile, tile])
        self.assertEqual(positions, [300, 600])
        image[900, 300, 1] ^= 1
        with self.assertRaisesRegex(ValueError, "two live"):
            layers["extract"](image, "dark", [tile, tile])
