"""Negative controls for the crossed WebGPU sampling and finish trial."""

from pathlib import Path
import runpy
import shutil
import tempfile
import unittest

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parents[1] / "evidence/verification/material-factorial"
STUDY = runpy.run_path(str(HERE / "verify.py"))


class MaterialFactorial(unittest.TestCase):
    def test_factor_effects_include_interaction(self):
        # Additive sampling and finish lower the base by 3 and 2, but the two
        # together lower it by 4, making the departure from additivity +1.
        values = {name: np.full((2, 5), value, dtype=float)
                  for name, value in zip(STUDY["NAMES"], (9, 6, 7, 5), strict=True)}
        report = STUDY["compare"](values)
        self.assertEqual(report["effects"], dict(samplingAtBaseFinish=-3, samplingAtDeepFinish=-2,
                                                  finishAtBaseSampling=-2, finishAtDeepSampling=-1,
                                                  interaction=1))
        values["sampling"][1, 3] = 10
        result = STUDY["compare"](values)["relativeToBase"]["sampling"]
        self.assertEqual(result["worseByThickness"], [0, 0, 0, 1, 0])
        self.assertEqual(result["closer"], 9)

    def test_one_wrong_planner_shader_or_finish_invalidates_the_pair(self):
        for key in ("planner", "shader", "finish", "footprints"):
            with self.subTest(key=key):
                report = STUDY["load"](HERE / "capture.json")
                runs = STUDY["design"](report)
                other = "deep" if key == "finish" else "base"
                runs["sampling", 2][key] = runs[other, 2][key]
                with self.assertRaises(AssertionError):
                    STUDY["design"](report)

    def test_duplicate_scale_and_software_adapter_fail(self):
        for field in ("device", "scale"):
            report = STUDY["load"](HERE / "capture.json")
            run = STUDY["design"](report)["deep", 2]
            if field == "scale":
                run[field] = 1
            else:
                run[field]["isFallbackAdapter"] = True
            with self.assertRaises(AssertionError):
                STUDY["design"](report)

    def test_unresponsive_dark_brick_region_is_independent_of_label_contrast(self):
        # Recompute directly from the paired blank glass, without the grader.
        peaks = []
        for name in STUDY["NAMES"]:
            path = HERE / "photos" / name
            run, = STUDY["load"](path / "capture.json")["runs"]
            draws = {r["n"]: r for r in run["draws"]}
            positions = [draws[i]["x"] for i in run["ids"][88:96]]
            self.assertEqual(positions, [88, 58, 34, 15, 4, 0, 4, 15])
            with Image.open(path / "samples.png") as image:
                cells = np.asarray(image).reshape(128, 2, 5, -1, 3)
                plate = cells[88:96, 1, 4].astype(int)
                peaks.append(int((plate.max(0) - plate.min(0)).max()))
        self.assertEqual(peaks, [3, 0, 4, 1])

    def test_rejects_an_incorrect_photo_position(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "trial"
            shutil.copytree(HERE / "photos/base", folder)
            info = STUDY["load"](folder / "capture.json")
            run, = info["runs"]
            stamp = run["ids"][88]
            draw, = [r for r in run["draws"] if r["n"] == stamp]
            draw["x"] += 3
            STUDY["save"](folder / "capture.json", info)
            with self.assertRaises(AssertionError):
                STUDY["INK"]["grade"](folder, apple=True, factorial=True)


if __name__ == "__main__":
    unittest.main()
