import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np

spec = importlib.util.spec_from_file_location("motion", Path(__file__).with_name("verify-shape-motion.py"))
motion = importlib.util.module_from_spec(spec)
spec.loader.exec_module(motion)


class ShapeMotionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = motion.STUDY / "motion/mac/dark/swiftui"
        timeline = json.loads((cls.folder / "timeline.json").read_text())
        cls.images = motion.frames(cls.folder, timeline)

    def test_exposed_edge_cannot_hide_a_stale_lens(self):
        images = self.images.copy()
        phases = motion.phase_from_backdrop(images)
        frame = np.flatnonzero(phases == 4)[-1]
        images[frame, 2, 420:598] = images[0, 2, 420:598]
        with patch.object(motion, "frames", return_value=images), self.assertRaisesRegex(AssertionError, "stale glass"):
            motion.grade(self.folder, "dark", "swiftui")

    def test_leak_at_the_first_pixel_beyond_the_cut(self):
        images = self.images.copy()
        images[-1, 2, 280] = 0
        with patch.object(motion, "frames", return_value=images), self.assertRaisesRegex(AssertionError, "clip leak"):
            motion.grade(self.folder, "dark", "swiftui")

    def test_foreground_must_cover_glass_and_exposed_content(self):
        images = self.images.copy()
        images[-1, 3, 281] = images[-1, 0, 281]
        with patch.object(motion, "frames", return_value=images), self.assertRaisesRegex(AssertionError, "foreground"):
            motion.grade(self.folder, "dark", "swiftui")

    def test_missing_position_and_reversal(self):
        skipped = motion.sweep_result([0, 1, 2, 2, 4, 3, 2, 1, 0])
        self.assertEqual(skipped["missing"], 1)
        with self.assertRaisesRegex(AssertionError, "out of order"):
            motion.sweep_result([1, 2, 3, 4, 2, 3, 1, 0])
