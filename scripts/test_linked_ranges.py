"""Guard against successful API reads masking broken gestures or stale glass."""
import json
from pathlib import Path
import runpy
from shutil import copytree
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PIL import Image

study = runpy.run_path(str(Path(__file__).with_name("verify-ranges.py")))


class SliderPixels(unittest.TestCase):
    def test_resting_shadow_preserves_the_rail_color_and_cap_geometry(self):
        for dark, color in ((False, (0, 122, 255)), (True, (10, 132, 255))):
            def edge(track):
                return study["slider_end"](track, "middle", 50, 1, (), dark=dark, archived=False)

            track = np.zeros((315, 3), dtype=np.int16)
            track[55:170] = color
            track[165:170] = np.rint(np.array(color) * .95)
            track[170:190] = 255
            self.assertEqual(edge(track), 170)
            for span, fill, reason in (
                (slice(167, 170), 0, "slider"),  # Three missing pixels exceed the two-pixel limit.
                (slice(167, 168), (0, 95, 241), "slider gap"),
                (slice(166, 167), np.rint(np.array(color) * .8), "slider gap"),
                (slice(105, 106), track[165], "slider gap"),  # Shadow far from the cap.
                (slice(170, 190), 0, "slider cap"),
                (slice(187, 190), 0, "slider cap right"),
                (slice(170, 173), color, "slider cap left"),
            ):
                with self.subTest(dark=dark, span=span), self.assertRaisesRegex(AssertionError, reason):
                    damaged = track.copy()
                    damaged[span] = fill
                    edge(damaged)


class LinkedRangeTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = copytree(study["ROOT"] / "x11/1.25", Path(temp.name) / "x11")

    def verify(self):
        study["verify"](self.folder, x11_scale=1.25, archived=True)

    def test_a_current_drag_cannot_keep_the_archived_resting_blue(self):
        with self.assertRaisesRegex(AssertionError, "high.*slider color"):
            study["pixels"](self.folder, "high", 80, 1.25, (), dark=False, archived=False)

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
