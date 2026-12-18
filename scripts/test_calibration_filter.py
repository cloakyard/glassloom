"""Regression checks for the paired profile and reproducible filter sweep."""
import json
from pathlib import Path
import runpy
import tempfile
import unittest

import numpy as np

verify = runpy.run_path(str(Path(__file__).with_name("verify-calibration-filter.py")))
layers = verify["layers"]
study = verify["STUDY"]
levels = verify["LEVELS"]


class FilterTests(unittest.TestCase):
    def test_lossless_atlas_and_wrong_shape(self):
        rng = np.random.default_rng(18)
        base = rng.integers(256, size=(3, 4, 5, 3), dtype=np.uint8)
        frames = rng.integers(256, size=(len(levels), *base.shape), dtype=np.uint8)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "samples.webp"
            verify["save"](path, frames, base)
            np.testing.assert_array_equal(verify["read"](path, len(levels), base), frames)
            with self.assertRaisesRegex(ValueError, "dimensions"):
                verify["read"](path, len(levels) - 1, base)

    def test_repeated_or_missing_setting(self):
        samples = np.array(levels, dtype=np.uint8)[:, None]
        with self.assertRaisesRegex(ValueError, "nine"):
            verify["check_levels"](samples[:-1])
        samples[5] = samples[1]
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            verify["check_levels"](samples)

    def test_paired_profile_respects_order_and_displacement_limits(self):
        scores = json.loads((study / "results.json").read_text())
        original = json.loads((layers["STUDY"] / "results.json").read_text())
        stripes = json.loads((verify["stripes"]["EDGE"] / "results.json").read_text())
        header, *lines = (study / "paired.calibration").read_text().splitlines()
        self.assertEqual(header, "glassloom-calibration-v2")
        profile = dict(line.split("=") for line in lines)
        self.assertEqual(profile["group.edge.falloff"], "1")
        for theme in ("light", "dark"):
            order = np.mean([original[theme][scene][str(step)]["default"]["order_error"]
                             for scene in layers["SCENES"][:-1] for step in verify["SHIFTS"]])
            edge = stripes[theme]["default"]["outer_2pt"]
            acceptable = []
            for level in levels:
                photo = scores[theme]["photos"][str(level)]["mean"]
                stripe = scores[theme]["stripes"][str(level)]["outer_2pt"]
                if (photo["order_error"] <= order and stripe["mae_pt"] < edge["mae_pt"]
                        and stripe["max_pt"] < edge["max_pt"]):
                    acceptable.append(level)
            selected = float(profile[f"{theme}.group.edge.filter"])
            self.assertAlmostEqual(selected, max(acceptable) / 255)

    def test_appearance_change_matches_individual_captures(self):
        for theme, name, level in (("light", "load", 32), ("dark", "auto", 255)):
            _, channels = layers["unpack"](layers["STUDY"] / f"{theme}-coffee.webp")
            base = channels[:, 0].reshape(-1, 168, 400, 3)
            captures = verify["read"](study / f"{theme}-coffee.webp", len(levels), base)
            native = layers["anchors"](layers["reference"](theme), "coffee", 0)
            window = layers["rgb"](study / f"{theme}-{name}.png")
            live, _ = layers["extract"](window, theme, native)
            np.testing.assert_array_equal(live, captures[levels.index(level), :4])
