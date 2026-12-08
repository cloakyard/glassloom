"""Guard the two-CPU replay against stale frames and mislabeled rendering paths."""
import json
from pathlib import Path
import runpy
import shutil
import tempfile
import unittest

scripts = Path(__file__).resolve().parent
grade = runpy.run_path(str(scripts/"verify-slider-load.py"))["grade"]


class SliderLoadTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        source = scripts.parent/"evidence/performance/direct/slider/forward/x11/direct"
        shutil.copytree(source, self.path, dirs_exist_ok=True)

    def test_wrong_render_path(self):
        with self.assertRaises(AssertionError):
            grade(self.path, "x11", "intermediate")

    def test_late_capture(self):
        path = self.path/"motion.json"
        data = json.loads(path.read_text())
        data["samples"][0]["shots"][-1] = [551, 580]
        path.write_text(json.dumps(data))
        with self.assertRaises(AssertionError):
            grade(self.path, "x11", "direct")

    def test_stale_held_thumb_fails(self):
        shutil.copyfile(self.path/"1-4.png", self.path/"0-4.png")
        with self.assertRaises(AssertionError):
            grade(self.path, "x11", "direct")

    def test_early_miss_remains_visible(self):
        shutil.copyfile(self.path/"1-0.png", self.path/"0-0.png")
        result = grade(self.path, "x11", "direct")
        self.assertGreater(result["drags"][0]["error_pt"][0], 90)
