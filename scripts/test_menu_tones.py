"""Guard the solid menu study against stale frames and false matches."""
import json
from pathlib import Path
import runpy
import shutil
import tempfile
import unittest

import numpy as np
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT/"evidence/interaction/menu/tones"
TONES = runpy.run_path(str(ROOT/"scripts/verify-menu-tones.py"))
TREE = runpy.run_path(str(ROOT/"scripts/verify-menu-tree.py"))
AFTER = STUDY/"macos/after/tones"


class MenuColors(unittest.TestCase):
    def test_fixed_swiftui_reference_and_validation_split(self):
        self.assertTrue(set(TONES["ANCHORS"]).isdisjoint(TONES["VALIDATION"]))
        self.assertEqual((len(TONES["ANCHORS"]), len(TONES["VALIDATION"])), (9, 6))
        for theme in ("light", "dark"):
            old = STUDY/"macos/before/tones"
            native = TONES["read"](old/theme/"swiftui", theme)[1]
            again = TONES["read"](AFTER/theme/"swiftui", theme)[1]
            self.assertTrue(np.array_equal(native, again))
            before = TONES["compare"](old, theme)
            with self.assertRaisesRegex(ValueError, "face"):
                TONES["check"](before, theme)
            after = TONES["compare"](AFTER, theme)
            TONES["check"](after, theme)
            for part in ("face", "rim", "panel"):
                self.assertLess(after["validation"][part], before["validation"][part])

    def copy_capture(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        path = Path(temporary.name)/"gpui"
        return shutil.copytree(AFTER/"dark/gpui", path)

    def test_rejects_stale_backdrop_even_when_the_menu_is_closed(self):
        path = self.copy_capture()
        shutil.copyfile(path/"closed-11-a3617a.png", path/"closed-12-d59f36.png")
        with self.assertRaisesRegex(ValueError, "backdrop"):
            TONES["read"](path, "dark")

    def test_rejects_a_missing_open_panel(self):
        path = self.copy_capture()
        shutil.copyfile(path/"closed-00-000000.png", path/"open-00-000000.png")
        with self.assertRaisesRegex(ValueError, "missing first command"):
            TONES["read"](path, "dark")

    def test_rejects_an_unclosed_menu(self):
        path = self.copy_capture()
        shutil.copyfile(path/"open-15-000000.png", path/"finish.png")
        with self.assertRaisesRegex(ValueError, "stale panel"):
            TONES["read"](path, "dark")

    def test_rejects_a_tint_left_on_return_to_black(self):
        path = self.copy_capture()
        frame = path/"open-15-000000.png"
        with Image.open(frame) as image:
            changed = image.convert("RGB")
        changed.putpixel((173, 105), (50, 60, 100))
        changed.save(frame)
        with self.assertRaisesRegex(ValueError, "black did not repeat"):
            TONES["read"](path, "dark")

    def test_wrong_host_order_and_unexpected_command_cannot_pass(self):
        path = self.copy_capture()
        receipt = path/"events.json"
        original = receipt.read_text()
        for field in ("reduceTransparency", "dark", "keyboardNavigation"):
            data = json.loads(original)
            data[field] = not data[field]
            receipt.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, field):
                TONES["read"](path, "dark")
        data = json.loads(original)
        data["events"].reverse()
        receipt.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "event order"):
            TONES["read"](path, "dark")
        data = json.loads(original)
        data["events"][1]["actions"] = 1
        receipt.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "interaction"):
            TONES["read"](path, "dark")

    def test_opaque_linux_trace_requires_commands_without_glass_work(self):
        folder = STUDY/"linux/light"
        data = json.loads((folder/"x11-1.json").read_text())
        for trace in ([], data["trace"]+["glass-worker launch_us=10"]):
            with self.assertRaisesRegex(AssertionError, "unexpected glass work"):
                TREE["grade"](folder, "x11-1", "light", dict(data, trace=trace), previews=True, opaque=True)


    def test_workbench_swatches_follow_the_real_panel_and_restore_defaults(self):
        def rgb(path):
            with Image.open(path) as image:
                return np.asarray(image.convert("RGB"))

        for theme in ("light", "dark"):
            swiftui = rgb(AFTER/theme/"swiftui/open-14-388fa3.png")
            samples = {}
            for mode in ("default", "edited", "compare"):
                frame = rgb(STUDY/"workbench"/f"{theme}-{mode}.png")
                # The SwiftUI panel sits unchanged beside the actual Linux menu.
                self.assertTrue(np.array_equal(frame[292:532, 24:264], swiftui[38:278, 52:292]))
                samples[mode] = frame[359:524, 325:489]
                for y, row in [(221, 431), (252, 359)]:
                    self.assertTrue(np.array_equal(frame[y, 302], frame[row, 405]))
                    self.assertTrue(np.array_equal(frame[y, 48], frame[row, 145]))
            neutral = 242 if theme == "light" else 20
            self.assertTrue((samples["edited"][0, 80] == neutral).all())
            self.assertTrue(np.array_equal(samples["compare"], samples["default"]))
            self.assertFalse(np.array_equal(samples["edited"], samples["default"]))
