"""Regression checks for the opaque button recording and grading paths."""
import json
from pathlib import Path
import runpy
import shutil
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

HERE = Path(__file__).resolve().parent
grade = runpy.run_path(str(HERE/"verify-opaque-button.py"))
record = runpy.run_path(str(HERE/"compare-opaque-button"))
DATA = grade["REFERENCE"]


class OpaqueButton(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)

    def test_capture_failure_restores_settings(self):
        state = {"contrast": "standard", "transparency": "off",
                 "settings-running": "no", "close-settings": ""}

        def ax(args, **kwargs):
            if len(args) == 3:
                state[args[1]] = args[2]
            return state[args[1]]

        def fail():
            self.assertEqual(state["transparency"], "on")
            raise RuntimeError("lost focus")

        with patch("subprocess.check_output", side_effect=ax), patch("subprocess.run"), patch("time.sleep"):
            with self.assertRaisesRegex(RuntimeError, "lost focus"):
                record["with_transparency"]("control", self.root, fail)
        self.assertEqual(state["transparency"], "off")
        self.assertEqual(json.loads((self.root/"settings.json").read_text()), {"before": "off", "after": "off"})

    def test_unrestored_desktop_rejected(self):
        (self.root/"settings.json").write_text('{"before":"off","after":"on"}')
        with self.assertRaises(AssertionError):
            grade["verify"](self.root, self.root)

    def test_swiftui_must_observe_system_setting(self):
        data = json.loads((DATA/"swiftui/light/clear/input.json").read_text())
        data["swiftuiReduced"] = 0
        (self.root/"input.json").write_text(json.dumps(data))
        with self.assertRaises(AssertionError):
            grade["mac_run"](self.root, "light", "clear")

    def test_disabled_activation_rejected(self):
        data = json.loads((DATA/"gpui/light/15/input.json").read_text())
        data["actions"]["disabled-ax"] += 1
        (self.root/"input.json").write_text(json.dumps(data))
        with self.assertRaises(AssertionError):
            grade["mac_run"](self.root, "light", 15)

    def test_stale_reentry_rejected(self):
        shutil.copytree(DATA/"gpui/light/15", self.root, dirs_exist_ok=True)
        shutil.copyfile(self.root/"rest.png", self.root/"reentered.png")
        with self.assertRaises(AssertionError):
            grade["mac_run"](self.root, "light", 15)

    def test_missing_or_reversed_label_rejected(self):
        with Image.open(DATA/"gpui/light/15/held.png") as image:
            for fill in (117, 255):
                with self.subTest(fill=fill), self.assertRaises(AssertionError):
                    image.paste((fill,)*3, (306, 166, 414, 194))
                    path = self.root/"held.png"
                    image.save(path)
                    grade["check_paint"](grade["read"](path), 2, 90, "light", 15, True, path)

    def test_wrong_linux_button_rejected(self):
        folder = self.root/"x11-1"
        folder.mkdir()
        data = json.loads((DATA/"linux/light/x11-1/input.json").read_text())
        data["counts"]["released-10"] = 2
        (folder/"input.json").write_text(json.dumps(data))
        with self.assertRaises(AssertionError):
            grade["linux"](self.root, "light")


if __name__ == "__main__":
    unittest.main()
