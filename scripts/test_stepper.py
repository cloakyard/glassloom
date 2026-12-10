"""Exercise failures that can look correct in a resting screenshot."""
import json
from pathlib import Path
import runpy
import shutil
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
verify = runpy.run_path(str(HERE/"verify-stepper.py"))
DATA = HERE.parent/"evidence/interaction/stepper"


class StepperTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((DATA/"light/gpui/input.json").read_text())

    def test_missing_repeat_or_burst(self):
        self.data["repeat"][2]["ms"] = self.data["repeat"][1]["ms"]+1
        with self.assertRaises(AssertionError):
            verify["timing"](self.data)
        self.data["repeat"].pop(2)
        with self.assertRaises(AssertionError):
            verify["timing"](self.data)

    def test_duplicate_even_if_final_value_is_right(self):
        for phase in ("blocked-disabled", "blocked-low", "blocked-high", "released", "outside", "cancelled"):
            with self.subTest(phase=phase):
                self.data["states"][phase]["actions"] += 1
                with self.assertRaises(AssertionError):
                    verify["timing"](self.data)
                self.data["states"][phase]["actions"] -= 1

    def test_idle_frame_cannot_replace_pressed_or_dimmed_arrows(self):
        for phase in ("pressed", "minimum", "disabled"):
            with self.subTest(phase=phase), tempfile.TemporaryDirectory() as temp:
                folder = Path(temp)/"gpui"
                shutil.copytree(DATA/"dark/gpui", folder)
                shutil.copy(folder/"rest.png", folder/(phase+".png"))
                with self.assertRaises(AssertionError):
                    verify["mac_run"](folder, "dark")

    def test_role_and_external_value_changes(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)/"gpui"
            shutil.copytree(DATA/"light/gpui", folder)
            for key, value in [("role", "AXSlider"), ("values", [10, 10, 10]), ("buttons", [])]:
                data = json.loads((DATA/"light/gpui/accessibility.json").read_text())
                data[key] = value
                (folder/"accessibility.json").write_text(json.dumps(data))
                with self.assertRaises(AssertionError):
                    verify["mac_run"](folder, "light")

    def test_linux_keyboard_focus_and_theme(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)/"light"
            shutil.copytree(DATA/"linux/light", root)
            with self.assertRaises(AssertionError):
                verify["linux"](root, "dark")
            receipt = root/"wayland-2/input.json"
            data = json.loads(receipt.read_text())
            data["focused"] = False
            receipt.write_text(json.dumps(data))
            with self.assertRaises(AssertionError):
                verify["linux"](root, "light")
