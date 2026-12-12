"""Guard the two-CPU replay against stale frames and mislabeled rendering paths."""
import json
from pathlib import Path
import runpy
import shutil
import tempfile
import unittest

scripts = Path(__file__).resolve().parent
load = runpy.run_path(str(scripts/"verify-slider-load.py"))
grade = load["grade"]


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

    def test_capture_intervals_remain_available_on_failure(self):
        for method in ("png", "ppm"):
            path = scripts.parent/f"evidence/linux/calibration/slider-capture/{method}.json"
            report = json.loads(path.read_text())
            self.assertEqual(report["capture"], method)
            self.assertEqual(report["summary"], load["capture_times"](report["intervals_ms"]))
            self.assertEqual(sum(row["shots"] for row in report["summary"].values()), 320)
            self.assertTrue(report["summary"]["x11"]["late"])

    def test_reject_missing_or_overlapping_intervals(self):
        path = scripts.parent/"evidence/linux/calibration/slider-capture/ppm.json"
        runs = json.loads(path.read_text())["intervals_ms"]
        shots = runs["forward/x11/direct"][0]
        shots.pop()
        with self.assertRaises(ValueError):
            load["capture_times"](runs)
        shots[-1][1] = 460
        shots.append([440, 475])
        with self.assertRaises(AssertionError):
            load["capture_times"](runs)

    def test_deferred_frames_match_the_recorded_paint_ids(self):
        dispatch = runpy.run_path(str(scripts/"verify-slider-dispatch.py"))
        root = scripts.parent/"evidence/linux/calibration/slider-capture"
        for backend in ("wayland", "x11"):
            archive = root/backend
            expected = json.loads((archive/"summary.json").read_text())
            with dispatch["windows"](archive) as windows:
                actual = dispatch["grade"](windows, backend, "light", "standard")
            self.assertEqual(actual, expected)
