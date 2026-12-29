"""Guard peer identity, geometry, announcements and bound state independently."""

import json
import runpy
import shutil
import tempfile
import unittest
from pathlib import Path

STUDY = runpy.run_path(str(Path(__file__).with_name("verify-desktop-sidebar.py")))
ARCHIVE = STUDY["ARCHIVE"]


def row(frame, name):
    return next(node for node in frame["ax"]["rows"] if node["label"] == name)


class SidebarTests(unittest.TestCase):
    def reject(self, step, damage, mode="sidebar", theme="light"):
        spec = next(s for s in STUDY["plan"]() if s["mode"] == mode)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = ARCHIVE / theme / mode
            folder = root / theme / mode
            shutil.copytree(source, folder)
            path = folder / "states.json"
            frames = json.loads(path.read_text())
            frame = next(f for f in frames if f["step"] == step)
            damage(frame)
            path.write_text(json.dumps(frames))
            with self.assertRaisesRegex(AssertionError, f"/{mode}/{step} "):
                STUDY["check_run"](root, theme, spec)

    def test_before_fix_does_not_expose_badges(self):
        """The same ink and labels previously accompanied a missing AXValue."""
        for theme in STUDY["THEMES"]:
            with self.subTest(theme=theme):
                folder = ARCHIVE / theme / "sidebar"
                before = json.loads((folder / "before.json").read_text())
                after = json.loads((folder / "states.json").read_text())
                self.assertEqual(
                    [r["step"] for r in before], ["initial", "zero", "large", "restore"]
                )
                for old in before:
                    new = next(r for r in after if r["step"] == old["step"])
                    self.assertEqual(old["image"], new["image"])
                    self.assertEqual(old["state"], new["state"])
                    self.assertIsNone(row(old, "Inbox")["badge"])
                    self.assertEqual(
                        row(new, "Inbox")["badge"], new["state"]["inbox"] or None
                    )

                def missing_value(f, source=before):
                    f["ax"]["rows"] = source[0]["ax"]["rows"]

                self.reject("initial", missing_value, theme=theme)

    def test_reordered_selection_lost_its_peer(self):
        def replace(frame):
            row(frame, "Saved")["id"] = 77

        self.reject("moved", replace)

    def test_hidden_descendant_drops_its_selection(self):
        def clear(frame):
            frame["state"]["selection"] = 3

        self.reject("hidden", clear)

    def test_shared_state_does_not_guarantee_actual_badge_paint(self):
        def stale(frame):
            frame["image"] = "zero.png"

        self.reject("large", stale, theme="dark")

    def test_missing_badge_event(self):
        def stale(frame):
            frame["ax"]["events"] = []

        self.reject("zero", stale)

    def test_repeat_must_not_reannounce_expansion(self):
        def duplicate(frame):
            frame["ax"]["events"] = [["AXRowExpanded", "Local"]]

        self.reject("repeat", duplicate)

    def test_held_click_must_not_retoggle(self):
        def stale(frame):
            row(frame, "Local")["expanded"] = False

        self.reject("release", stale)

    def test_clipped_row_contains_only_visible_area(self):
        def unclipped(frame):
            row(frame, "Archive")["frame"][3] = 32

        self.reject("expanded", unclipped, "sidebar-scroll")

    def test_nested_selection_must_match_native_scroll(self):
        def stale(frame):
            frame["image"] = "end.png"

        self.reject("leaf", stale, "deep", "dark")

    def test_stale_focus_on_offscreen_ancestor(self):
        def focus(frame):
            row(frame, "Level 1")["focused"] = True

        self.reject("leaf", focus, "deep")


if __name__ == "__main__":
    unittest.main()
