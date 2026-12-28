"""Exercise the replay assertions independently of browser launch."""
from pathlib import Path
import runpy
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
checks = runpy.run_path(str(Path(__file__).with_name("verify-picker-parity.py")))
read = checks["load"]
archive = checks["PROOF"]


class PickerParity(unittest.TestCase):
    def setUp(self):
        self.run_data = read(archive/"web/chromium.json")["runs"]["iPad/reduced"]
        self.frames = self.run_data["frames"]

    def compare(self):
        checks["compare"](self.run_data, archive/"web/chromium/iPad/reduced", "iPad", "reduced")

    def test_representative(self):
        self.compare()

    def test_rigid_transit(self):
        path = archive.parent / "picker/travel/web"
        capture = read(path/"chromium.json")["runs"]["iPhone/standard"]
        checks["compare"](capture, path/"chromium/iPhone/standard", "iPhone", "standard")
        capture["frames"]["mid"]["width"] = 104
        with self.assertRaises(AssertionError):
            checks["compare"](capture, path/"chromium/iPhone/standard", "iPhone", "standard")

    def test_early_edit(self):
        self.frames["dragged"]["edits"] = [2]
        with self.assertRaises(AssertionError):
            self.compare()

    def test_uncommitted_choice_moved(self):
        self.frames["mid"]["centerX"] = 160
        with self.assertRaises(AssertionError):
            self.compare()

    def test_label_feedback_lost(self):
        self.frames["mid"]["opacity"] = [1, 1, 1]
        with self.assertRaises(AssertionError):
            self.compare()

    def test_wrong_landing_pixels(self):
        with self.assertRaises(AssertionError):
            checks["frame"](archive/"web/chromium/iPad/reduced/rest.png", 2, "released", True)

    def test_keyboard_value_moved_with_focus(self):
        self.run_data["preview"] = self.run_data["commit"]
        with self.assertRaises(AssertionError):
            self.compare()

    def test_focus_stuck(self):
        self.run_data["commit"]["focus"] = 2
        with self.assertRaises(AssertionError):
            self.compare()

    def test_cropped_contact(self):
        points = read(archive/"iPhone/standard/input.json")
        with self.assertRaises(ValueError):
            checks["check_contacts"](points[:-1], {"width": 402, "height": 874})


if __name__ == "__main__":
    unittest.main()
