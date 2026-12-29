"""Reject mismatches between painted toolbar state and platform events."""
import json
from pathlib import Path
import runpy
import shutil
import tempfile
import unittest

study = runpy.run_path(str(Path(__file__).with_name("verify-toolbar-guests.py")))
guests = study["MAC"]["ARCHIVE"].parent / "guests"


class GuestToolbarTests(unittest.TestCase):
    def fixture(self, guest):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        shutil.copytree(guests / guest, root, dirs_exist_ok=True)
        return root

    def damage(self, guest, mode, step, mutate):
        root = self.fixture(guest)
        path = root / mode / "states.json"
        states = json.loads(path.read_text())
        mutate(next(s for s in states if s["step"] == step))
        path.write_text(json.dumps(states))
        with self.assertRaisesRegex(AssertionError, f"{mode}/{step}.png"):
            study["grade"](root)

    def test_disabled_click_lost_focus(self):
        def clear_focus(state):
            for node in state["peers"]:
                node["focused"] = False

        self.damage("ubuntu", "fixed-ltr", "disabled", clear_focus)

    def test_late_release_ran_a_replacement(self):
        self.damage("windows", "custom-rtl", "late",
                    lambda state: state["status"]["calls"].append("Save"))

    def test_buttons_became_top_level(self):
        def ungroup(state):
            for node in state["peers"]:
                if node["role"] == "Button":
                    node["parent"] = "Window"

        self.damage("windows", "native-ltr", "width-0", ungroup)

    def test_keyboard_highlight_not_repainted(self):
        root = self.fixture("ubuntu")
        group = root / "custom-rtl"
        shutil.copyfile(group / "shown-submenu.png", group / "skip.png")
        with self.assertRaisesRegex(AssertionError, "custom-rtl/skip.png"):
            study["grade"](root)

    def test_stale_press_frame(self):
        root = self.fixture("windows")
        group = root / "fixed-ltr"
        shutil.copyfile(group / "back.png", group / "pressed.png")
        with self.assertRaisesRegex(AssertionError, "fixed-ltr/pressed.png"):
            study["grade"](root)

    def test_title_after_commands(self):
        def move_title(state):
            nodes = state["peers"]
            title = next(n for n in nodes if n["name"] == "Places")
            nodes.remove(title)
            nodes.append(title)

        self.damage("windows", "native-rtl", "width-2", move_title)
