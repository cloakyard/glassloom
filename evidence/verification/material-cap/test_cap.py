"""Negative checks plus direct measurement of the photographed brick reversal."""

from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
S = runpy.run_path(str(HERE / "verify.py"))


class CappedSampling(unittest.TestCase):
    def setUp(self):
        self.current = S["load"](HERE / "capture.json")
        self.previous = S["load"](S["F"]["HERE"] / "capture.json")

    def test_preserve_the_finish_and_real_adapter(self):
        for field, value in (("finish", "0"*64), ("adapter", "software"), ("scale", 1)):
            with self.subTest(field=field):
                info = S["load"](HERE / "capture.json")
                info["center"]["observations"][0][field] = value
                with self.assertRaises(AssertionError):
                    S["design"](info, self.previous)

    def test_same_observed_read_region(self):
        self.current["center"]["observations"][0]["footprints"][-1]["width"] += 1
        with self.assertRaises(AssertionError):
            S["design"](self.current, self.previous)

    def test_distinct_sampling_program(self):
        for cap, local in zip(self.current["cap"]["observations"], self.current["center"]["observations"], strict=True):
            local["shader"] = cap["shader"]
        with self.assertRaises(AssertionError):
            S["design"](self.current, self.previous)

    def test_wrong_row(self):
        original = HERE / "quarter/center"
        with TemporaryDirectory() as directory:
            out = Path(directory)
            info = S["load"](original / "capture.json")
            run, = info["runs"]
            draw, = (d for d in run["draws"] if d["n"] == run["ids"][88])
            draw["y"] += 1
            S["save"](out / "capture.json", info)
            for file in ("masks.png", "samples.png"):
                (out / file).write_bytes((original / file).read_bytes())
            with self.assertRaises(AssertionError):
                S["INK"]["grade"](out, apple=True, factorial=True, quarter=True)

    def test_response_under_dark_ultra_thick(self):
        def peak(path):
            with Image.open(path / "samples.png") as atlas:
                cells = np.asarray(atlas).reshape(128, 2, 5, -1, 3)
                # Blank half, last plate. Compare identical locations across time.
                roi = cells[88:96, 1, 4].astype(int)
                return int((roi.max(0) - roi.min(0)).max())

        self.assertEqual(peak(HERE / "photos/cap"), 0)
        self.assertEqual(peak(HERE / "photos/center"), 3)
        self.assertEqual(peak(HERE / "quarter/sampling"), 0)
        self.assertGreater(peak(HERE / "quarter/center"), 0)


if __name__ == "__main__":
    unittest.main()
