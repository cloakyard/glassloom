"""A matching final frame alone cannot establish split-view behavior."""
import json
from pathlib import Path
import runpy
import unittest

import numpy as np
from PIL import Image

study = runpy.run_path(str(Path(__file__).with_name("verify-splits.py")))
ROOT = study["REFERENCE"]


class SplitTest(unittest.TestCase):
    def test_divider_must_be_continuous_and_one_point(self):
        with Image.open(ROOT/"light/swiftui/initial.png") as source:
            original = np.asarray(source.convert("RGB"), dtype=np.int16)
        for rows, column in [(slice(70, 75), 447), (slice(32, 208), 446)]:
            image = original.copy()
            image[rows, column] = original[rows, 446 if column == 447 else 447]
            with self.subTest(column=column), self.assertRaises(AssertionError):
                study["measure"](image, 2, "light", "initial")

    def test_a_missed_grab_or_wrong_axis_must_fail(self):
        data = json.loads((ROOT/"results.json").read_text())["light"]
        for step in ["grip", "grip-vertical", "top", "trailing"]:
            frames = data["gpui"]["leading_sizes_pt"].copy()
            frames[step] = frames["initial"]
            with self.subTest(step=step), self.assertRaises(AssertionError):
                study["compare"](data["swiftui"], dict(leading_sizes_pt=frames), 2)

    def test_accessible_values_focus_and_limits_are_independent(self):
        root = ROOT/"linux/light"
        frames = json.loads((root/"results.json").read_text())["x11-1"]["leading_sizes_pt"]
        for step, label, key, value in [("tab", "Column width", "focused", False),
                                        ("wrong-axis", "Row height", "value", 104),
                                        ("ax-row", "Row height", "value", 48),
                                        ("leading", "Column width", "limits", [0, 399, 8])]:
            tree = json.loads((root/"x11-1/accessibility.json").read_text())
            tree[step][label][key] = value
            with self.subTest(step=step), self.assertRaises(AssertionError):
                study["check_accessibility"](tree, frames)
