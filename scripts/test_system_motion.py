"""Guard desktop and app motion precedence, redraws and accessible progress."""
import json
from pathlib import Path
import runpy
import unittest

import numpy as np
from PIL import Image

MOTION = runpy.run_path(str(Path(__file__).with_name("verify-system-motion.py")))
SOURCE = MOTION["ACTIVITY"]/"system-motion"


class SystemMotion(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((SOURCE/"dark/results.json").read_text())["wayland-2"]
        with Image.open(SOURCE/"dark/wayland-2.png") as frame:
            self.pixels = np.array(frame)

    def grade(self):
        MOTION["grade"](self.pixels, self.data, "dark", "wayland-2")

    def test_reduced_motion_from_first_draw(self):
        self.grade()
        self.data["phases"]["startup"]["first"] = "false"
        with self.assertRaisesRegex(AssertionError, "preference"):
            self.grade()

    def test_desktop_does_not_clear_app_request_or_wake_idle_view(self):
        held = self.data["phases"]["held"]
        held["last"] = "false"
        with self.assertRaisesRegex(AssertionError, "preference"):
            self.grade()
        held["last"] = "true"
        held["frames"] += 1
        with self.assertRaisesRegex(AssertionError, "idle view"):
            self.grade()

    def test_both_controls_must_resume(self):
        rows = np.vsplit(self.pixels, len(MOTION["PHASES"]))
        for sample in np.hsplit(rows[1], 3):
            sample[:, -64:] = rows[0][:, -64:]
        with self.assertRaisesRegex(AssertionError, "motion missing"):
            self.grade()

    def test_static_pose_must_still_expose_indeterminate_progress(self):
        self.data["phases"]["local"]["nodes"]["Download"]["busy"] = False
        with self.assertRaises(AssertionError):
            self.grade()
