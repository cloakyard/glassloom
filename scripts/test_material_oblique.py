"""Fail on stale exposure, swapped phases, mixed devices or undercounted work."""
import gzip
import json
from pathlib import Path
import runpy
import unittest

import numpy as np

study = runpy.run_path(str(Path(__file__).with_name("verify-material-oblique.py")))
folder = study["HERE"]


class PackagedMotion(unittest.TestCase):
    def test_frozen_glass_over_a_moving_photo(self):
        scene = dict(photo="brick", frames=3)
        samples = np.full((3, 4, 12, 32, 4), 255, np.uint8)
        samples[:, :, 0, :, :3] = np.array([30, 60, 30])[:, None, None, None]
        samples[1, :, 1:6, :, :3] = 210
        study["check_pixels"](samples, scene)
        samples[1, :, 3] = samples[0, :, 3]
        with self.assertRaisesRegex(AssertionError, "Frozen material"):
            study["check_pixels"](samples, scene)

    def test_fractional_copy_includes_ultra_thick_outer_texel(self):
        areas = [study["copy_area"](r, 1.5, 4) for r in study["BLUR"]]
        self.assertEqual(areas, [56448] * 4 + [62720])

    def test_missing_webgl_run(self):
        with self.assertRaisesRegex(AssertionError, "Missing renderer"):
            study["archived"]({"runs":[{"name":"webgpu"}]})


class ObliqueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads((folder / "capture.json").read_text())
        cls.packed = gzip.decompress((folder / "base.rgba.gz").read_bytes())

    def sample(self, index):
        scenes = list(study["scenes"]())
        start = sum(s["frames"] for s in scenes[:index]) * study["BYTES"]
        end = start + scenes[index]["frames"] * study["BYTES"]
        return scenes[index], np.frombuffer(self.packed[start:end], np.uint8).reshape(-1,4,12,32,4).copy()

    def test_stale_exposure_on_an_individual_thickness(self):
        scene, samples = self.sample(0)
        samples[1, :, 9] = samples[0, :, 9]
        with self.assertRaisesRegex(AssertionError, "Stale exposed source"):
            study["check_pixels"](samples, scene)

    def test_reversed_slope_at_fractional_scale(self):
        scene, samples = self.sample(44)
        self.assertEqual(scene["scale"], 1.5)
        with self.assertRaisesRegex(AssertionError, "Wrong stripe phase"):
            study["check_pixels"](samples, dict(scene, slope=-scene["slope"]))

    def test_reversed_photo_path_cannot_hide_a_late_frame(self):
        scene, samples = self.sample(8)
        samples[-2, 0, 2, 1, 0] ^= 1
        with self.assertRaisesRegex(AssertionError, "Reverse photo path"):
            study["check_pixels"](samples, scene)

    def test_missing_repeats_or_other_gpu(self):
        for mutation in ("pair", "adapter", "passes", "copy", "upload"):
            with self.subTest(mutation=mutation):
                timing = json.loads((folder / "default.json").read_text())
                if mutation == "pair":
                    timing["timing"].pop()
                elif mutation == "adapter":
                    timing["adapter"] = "Different adapter"
                else:
                    timing["timing"][-1]["operations"][3][mutation] = 0
                with self.assertRaises((AssertionError, ValueError)):
                    study["costs"](self.report, timing, False)

    def test_grade_every_material_and_match_synchronized_sources(self):
        result = study["summarize"](folder, self.report)
        self.assertEqual(result["matchingWebGL"], 132)
        self.assertEqual(result["frames"], 4596)
        self.assertEqual(result["variation"]["width"]["higherByThickness"], [15,12,25,3,1])
        self.assertEqual(result["variation"]["photo"]["higherByThickness"], [4,4,6,2,2])


if __name__ == "__main__":
    unittest.main()
