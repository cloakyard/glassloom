"""A settled screenshot must not hide a wrong initial theme or a dropped update."""
import json
from pathlib import Path
import runpy
import unittest

APPEARANCE = runpy.run_path(str(Path(__file__).with_name("verify-menu-appearance.py")))
STUDY = APPEARANCE["MENU"]/"appearance"


class MenuAppearance(unittest.TestCase):
    def test_previous_dark_launch_fails_even_though_samples_match(self):
        before = json.loads((STUDY/"before.json").read_text())
        after = json.loads((STUDY/"results.json").read_text())
        for desktop in APPEARANCE["DESKTOPS"]:
            old = before[desktop]
            self.assertEqual(old["mapped"], after[f"live/dark/{desktop}"]["mapped"])
            self.assertEqual(old["steps"]["initial"]["renders"][:2], ["light", "light"])
            with self.assertRaisesRegex(AssertionError, "appearance sequence"):
                APPEARANCE["grade"](old, "live", "dark", desktop)

    def test_late_snapshot_must_reach_the_open_process(self):
        row = json.loads((STUDY/"results.json").read_text())["live/late/wayland-2"]
        row["steps"]["recovered"]["renders"] = ["light"]
        with self.assertRaisesRegex(AssertionError, "appearance sequence"):
            APPEARANCE["grade"](row, "live", "late", "wayland-2")

    def test_reported_change_is_insufficient_without_repaint(self):
        row = json.loads((STUDY/"results.json").read_text())["opaque/light/x11-1"]
        row["steps"]["changed"]["rgb"] = row["steps"]["opened"]["rgb"]
        with self.assertRaisesRegex(AssertionError, "window pixels"):
            APPEARANCE["grade"](row, "opaque", "light", "x11-1")

    def test_selection_after_switch_must_fire_once(self):
        row = json.loads((STUDY/"results.json").read_text())["live/dark/x11-2"]
        row["steps"]["selected"]["states"][0] = "Fine / 2"
        with self.assertRaisesRegex(AssertionError, "command"):
            APPEARANCE["grade"](row, "live", "dark", "x11-2")
