"""Check mismatches between UI Automation and the pixels it is supposed to change."""
import json
from pathlib import Path
import runpy
from shutil import copytree, copyfile
from tempfile import TemporaryDirectory
import unittest

study = runpy.run_path(str(Path(__file__).with_name("verify-windows-components.py")))


class WindowsRangesTest(unittest.TestCase):
    def test_external_resize_needs_writable_ranges_and_the_new_focus(self):
        source = study["ROOT"] / "splits/windows/light"
        for key, wrong in [("read_only", True), ("focused", False), ("value", 48)]:
            with self.subTest(key=key), TemporaryDirectory() as temp:
                folder = copytree(source, Path(temp) / "trial")
                data = json.loads((source / "ranges.json").read_text())
                data["ax-row"]["Row height"][key] = wrong
                (folder / "ranges.json").write_text(json.dumps(data))
                with self.assertRaises(AssertionError):
                    study["verify"]("splits", folder, "light")

    def test_correct_values_cannot_hide_a_stale_control(self):
        for name, stale, current in [("slider", "snap", "left"), ("stepper", "rest", "repeat-end")]:
            with self.subTest(name=name), TemporaryDirectory() as temp:
                source = study["ROOT"] / name / "windows/dark"
                folder = copytree(source, Path(temp) / "trial")
                copyfile(folder / (stale + ".png"), folder / (current + ".png"))
                with self.assertRaises(AssertionError):
                    study["verify"](name, folder, "dark")
