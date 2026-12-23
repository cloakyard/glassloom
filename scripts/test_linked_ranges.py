"""Guard against successful API reads masking broken gestures or stale glass."""
import json
from pathlib import Path
import runpy
from shutil import copytree
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

study = runpy.run_path(str(Path(__file__).with_name("verify-ranges.py")))


class LinkedRangeTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = copytree(study["ROOT"] / "x11/1.25", Path(temp.name) / "x11")

    def verify(self):
        study["verify"](self.folder, x11_scale=1.25, archived=True)

    def test_a_current_drag_cannot_keep_the_archived_resting_blue(self):
        with self.assertRaisesRegex(AssertionError, "high.*slider color"):
            study["verify"](self.folder, x11_scale=1.25)

    def test_a_disabled_click_cannot_silently_take_focus(self):
        path = self.folder / "ranges.json"
        data = json.loads(path.read_text())
        data["blocked-slider"]["Fine adjustment"]["focused"] = False
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(AssertionError, "blocked-slider"):
            self.verify()

    def test_one_extra_callback_is_visible_even_after_the_value_is_restored(self):
        path = self.folder / "app.log"
        path.write_text(path.read_text().replace("stepper 30", "stepper 30\nstepper 35", 1))
        with self.assertRaisesRegex(AssertionError, "callbacks"):
            self.verify()

    def test_the_preview_must_change_even_when_both_control_pixels_match(self):
        with Image.open(self.folder / "middle.png") as start, Image.open(self.folder / "high.png") as high:
            box = (50, 180, 450, 250)
            high.paste(start.crop(box), box)
            high.save(self.folder / "high.png")
        with self.assertRaisesRegex(AssertionError, "frosted"):
            self.verify()
