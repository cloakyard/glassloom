"""Reject stale screenshots, stale preferences, disappearing ink and frozen live plates."""

import json
import runpy
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

STUDY = runpy.run_path(str(Path(__file__).with_name("verify-material-motion.py")))
ROOT = STUDY["ROOT"]


class MaterialMotion(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name)
        for filename in ("capture.json", "samples.png", "masks.png"):
            (self.path / filename).write_bytes((ROOT / filename).read_bytes())

    def damage_record(self, change):
        path = self.path / "capture.json"
        record = json.loads(path.read_text())
        change(record["runs"][0])
        path.write_text(json.dumps(record))
        with self.assertRaises(AssertionError):
            STUDY["grade"](self.path)

    def test_require_physical_adapter(self):
        with self.assertRaises(AssertionError):
            STUDY["grade"](self.path, apple=True)
        path = self.path / "capture.json"
        record = json.loads((ROOT / "apple/capture.json").read_text())
        record["runs"][0]["renderer"]["isFallbackAdapter"] = True
        path.write_text(json.dumps(record))
        with self.assertRaises(AssertionError):
            STUDY["grade"](self.path, apple=True)

    def test_same_screenshot_twice(self):
        def repeat(run):
            run["ids"][1] = run["ids"][0]

        self.damage_record(repeat)

    def test_stale_preference(self):
        def stale(run):
            first_high = run["ids"][2 * STUDY["PER_SCENE"]]
            draw = next(d for d in run["draws"] if d["n"] == first_high)
            draw["high"] = False

        self.damage_record(stale)

    def damage_samples(self, change):
        path = self.path / "samples.png"
        with Image.open(path) as image:
            frames = np.array(image)
        change(frames.reshape(-1, 2, 5, frames.shape[1], 3))
        Image.fromarray(frames).save(path)
        with self.assertRaises(AssertionError):
            STUDY["grade"](self.path)

    def test_missing_ink(self):
        def erase(frames):
            frames[0, 0, 0, 0] = frames[0, 1, 0, 0]

        self.damage_samples(erase)

    def test_one_frozen_plate(self):
        def freeze(frames):
            frames[1 : STUDY["PER_SCENE"], :, 3] = frames[0, :, 3]

        self.damage_samples(freeze)


class MetalMotion(unittest.TestCase):
    def test_stale_settings_queries_and_lenses(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for image in ("masks.png", "samples.png"):
                (folder / image).write_bytes((ROOT / "metal" / image).read_bytes())
            for field, value in (("high", False), ("reads", 1), ("lenses", 10)):
                record = json.loads((ROOT / "metal/capture.json").read_text())
                record["runs"][0]["draws"][2 * STUDY["PER_SCENE"]][field] = value
                (folder / "capture.json").write_text(json.dumps(record))
                with self.subTest(field=field), self.assertRaises(AssertionError):
                    STUDY["grade"](folder, metal=True)

    def test_paired_trials(self):
        path = ROOT / "metal/comparison.json"
        grade = STUDY["grade_reader"]
        for key, value in (("reads", 1), ("variant", "baseline"), ("ns", [1.] * 15),
                           ("ns", [1.] * 15 + [float("nan")])):
            report = json.loads(path.read_text())
            report["trials"][1][key] = value
            with self.subTest(key=key), self.assertRaises(AssertionError):
                grade(report, report["sha256"])
        with self.assertRaises(AssertionError):
            grade(json.loads(path.read_text()), "0" * 64)


if __name__ == "__main__":
    unittest.main()
