"""Check the opaque trigger and edge comparisons against their recorded frames."""
import json
from pathlib import Path
import runpy
import unittest

import numpy as np
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
MENU = ROOT/"evidence/interaction/menu"
STUDY = MENU/"finish"
TONES = runpy.run_path(str(ROOT/"scripts/verify-menu-tones.py"))
TREE = runpy.run_path(str(ROOT/"scripts/verify-menu-tree.py"))


def rgb(path):
    with Image.open(path) as frame:
        return np.array(frame.convert("RGB"), dtype=np.int16)


class MenuFinish(unittest.TestCase):
    def test_trigger_and_corners_improve_on_unseen_colors(self):
        for theme in ("light", "dark"):
            old = MENU/"tones/macos/after/tones"
            new = STUDY/"macos/tones"
            for name in TONES["STEPS"]:
                path = f"{theme}/swiftui/{name}.png"
                np.testing.assert_array_equal(rgb(old/path), rgb(new/path))
            before = TONES["compare"](old, theme, finish=True)
            after = TONES["compare"](new, theme, finish=True)
            TONES["check"](after, theme)
            for key in ("closed_fill", "open_fill", "closed_control", "open_control",
                        "corners", "panel", "rim"):
                self.assertLess(after["validation"][key], before["validation"][key], (theme, key))
            self.assertLessEqual(after["validation"]["inner"], before["validation"]["inner"])

    def test_missing_glyph_cannot_pass_on_a_matching_background(self):
        source = STUDY/"macos/tones"
        result = json.loads((source/"results.json").read_text())["dark"]
        for state in ("closed", "open"):
            path = f"dark/gpui/{state}-14-388fa3.png"
            control = rgb(source/path)[78:102, 98:186]
            for mark, cols in [("label", slice(11, 61)), ("arrow", slice(69, 81))]:
                damaged = control.copy()
                damaged[4:20, cols] = control[6, 5]
                # A single dark pixel in the empty region must not count as a mark.
                damaged[9, cols.start] = 0
                result["colors"]["388fa3"][state] = TONES["trigger_metrics"](control, damaged)
                with self.assertRaisesRegex(ValueError, f"{state} missing {mark}"):
                    TONES["check"](result, "dark")
            result["colors"]["388fa3"][state] = TONES["trigger_metrics"](control, control)

    def test_solid_trigger_requires_state_and_enabled_label(self):
        frame = np.zeros((340, 640, 3), dtype=np.int16)
        frame[78:102, 96:187] = (52, 132, 151)
        with self.assertRaisesRegex(AssertionError, "missing trigger label"):
            TREE["check_trigger"](frame, 96, 1, "light", False)
        with self.assertRaisesRegex(AssertionError, "trigger fill"):
            TREE["check_trigger"](frame, 96, 1, "light", True)

    def test_live_menus_match_the_earlier_atlas_and_accessibility_tree(self):
        for theme in ("light", "dark"):
            baseline = MENU/"tree/previews/linux"/theme
            for desktop in TREE["DESKTOPS"]:
                filename = f"{desktop}.json"
                expected = json.loads((baseline/filename).read_text())
                current = json.loads((STUDY/"translucent"/theme/filename).read_text())
                self.assertEqual(current["steps"], expected["steps"])
                # Grade the new capture hashes against the existing pixel atlas.
                TREE["grade"](baseline, desktop, theme, current, previews=True)

    def test_live_workbench_tracks_all_five_settings(self):
        for theme in ("light", "dark"):
            native = STUDY/"macos/tones"/theme/"swiftui"
            a, b = (rgb(native/f"{state}-14-388fa3.png") for state in ("open", "closed"))
            colors = [a[177, 174], a[105, 174], b[86, 104], a[86, 104]]
            samples = {}
            for mode in ("default", "edited", "compare"):
                prefix = STUDY/"workbench"/f"{theme}-{mode}"
                panel, rest = rgb(f"{prefix}.png"), rgb(f"{prefix}-closed.png")
                rows = [195, 221, 247, 273]
                for view in (panel, rest):
                    np.testing.assert_array_equal(view[306:546, 24:264], a[38:278, 52:292])
                    np.testing.assert_array_equal(view[rows, 48], colors)
                live = panel[rows, 302]
                np.testing.assert_array_equal(live, rest[rows, 302])
                np.testing.assert_array_equal(live[:3], [panel[445, 405], panel[373, 405], rest[354, 336]])
                # The panel shadow falls across the open control.
                np.testing.assert_allclose(live[3], panel[354, 336], atol=2)
                samples[mode] = np.stack([view[306:546, 284:524] for view in (panel, rest)])
                if mode == "edited":
                    neutral = 242 if theme == "light" else 20
                    self.assertTrue((live[:2] == neutral).all())
                    host = np.array([56, 143, 163])
                    end = 0 if theme == "light" else 255
                    for fill, amount in zip(live[2:], (0.25, 0.5)):
                        np.testing.assert_allclose(fill, host + (end-host)*amount, atol=0.5)
                    # The smaller radius puts the flat face inside this corner.
                    np.testing.assert_array_equal(panel[375, 328], live[0])
                else:
                    self.assertFalse(np.array_equal(panel[375, 328], live[0]))
            np.testing.assert_array_equal(samples["default"], samples["compare"])
