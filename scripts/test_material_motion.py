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


if __name__ == "__main__":
    unittest.main()
