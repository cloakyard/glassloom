"""Check touch rim registration and native Reduce Motion states at both capture scales."""
import json
from pathlib import Path
import runpy
import tempfile
import unittest

import numpy as np
from PIL import Image

HERE = Path(__file__).parent
controls = runpy.run_path(str(HERE/"verify-interaction.py"))
switch = runpy.run_path(str(HERE/"verify-touch-switch.py"))


def frame(scale, center, width, *, white=False, rail=False):
    """Synthetic scanlines with independent cap, shoulder and rail positions."""
    pixels = np.full((78*scale, 320*scale, 3), (52, 140, 160), np.uint8)
    left = round((center-width/2)*scale)
    right = left + width*scale
    pixels[25*scale:53*scale, left:right] = (20, 90, 105)
    if rail:
        pixels[37*scale:41*scale, 34*scale:center*scale] = (0, 119, 250)
    if white:
        pixels[29*scale:49*scale, left:right] = 255
    return Image.fromarray(pixels)


def fixture(root, scale):
    for mode in ("standard", "reduced"):
        folder = root/mode
        folder.mkdir()
        reduced = mode == "reduced"
        conditions = dict(os="Version 27.3", scale=scale, reduceMotion=reduced,
                          increaseContrast=False, reduceTransparency=False)
        (folder/"conditions.json").write_text(json.dumps(conditions))
        timing = {}
        for i, phase in enumerate(controls["PHASES"]):
            lifted = not reduced and phase in ("held", "mid", "dragged")
            frame(scale, 160, 134 if lifted else 118).save(folder/f"button-{phase}.png")
            # Both lenses trail the 160 pt midpoint by 15 pt.
            frame(scale, [76, 76, 145, 244, 244][i], 104 if lifted else 76).save(folder/f"selection-{phase}.png")
            frame(scale, [106, 106, 145, 206, 206][i], 58 if lifted else 37, white=not lifted,
                  rail=True).save(folder/f"slider-{phase}.png")
            for name, centers in (("switch-on", [150, 150, 156, 172, 172]),
                                  ("switch-off", [172, 172, 166, 150, 150])):
                timing[name] = dict(down=1, movementBegan=2, up=3, frames=dict(held=1.5, released=3.5))
                frame(scale, centers[i], 58 if lifted else 37, white=not lifted).save(folder/f"{name}-{phase}.png")
        (folder/"timeline.json").write_text(json.dumps(dict(scale=scale, movieSeconds=timing)))


class TouchRims(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.sheet = Image.new("RGB", (932, 447))

    def test_delayed_positions_and_solid_caps(self):
        for scale in (2, 3):
            with self.subTest(scale=scale):
                run = self.root/str(scale)
                run.mkdir()
                fixture(run, scale)
                controls["verify"](run, True)
                report = json.loads((run/"results.json").read_text())
                for name in ("slider", "selection"):
                    self.assertEqual(report["standard"][name]["mid"]["centerX"], 145)
                self.assertEqual(report["standard"]["slider"]["held"]["width"], 58)
                self.assertEqual(report["reduced"]["slider"]["held"]["width"], 37)
                standard = switch["measure"](run, "standard", self.sheet)
                reduced = switch["measure"](run, "reduced", self.sheet)
                for name in ("switch-on", "switch-off"):
                    self.assertEqual(standard[name]["held"]["rim_span_pt"], 58)
                    self.assertEqual(reduced[name]["held"]["white_width_pt"], 37)

    def test_stale_or_transparent_reduced_slider_fails(self):
        fixture(self.root, 2)
        for white, center in ((True, 106), (False, 145)):
            frame(2, center, 37 if white else 58, white=white, rail=True).save(self.root/"reduced/slider-mid.png")
            with self.assertRaises(AssertionError):
                controls["verify"](self.root, True)

    def test_missing_picker_shoulder_fails(self):
        fixture(self.root, 2)
        with Image.open(self.root/"standard/selection-mid.png") as image:
            pixels = np.array(image)
        pixels[27*2] = pixels[0]
        Image.fromarray(pixels).save(self.root/"standard/selection-mid.png")
        with self.assertRaisesRegex(AssertionError, "Missing rim"):
            controls["verify"](self.root, True)

    def test_switch_checks_each_motion_policy(self):
        fixture(self.root, 3)
        for mode, white in (("standard", True), ("reduced", False)):
            frame(3, 150, 37 if white else 58, white=white).save(self.root/mode/"switch-on-held.png")
            with self.assertRaises(AssertionError):
                switch["measure"](self.root, mode, self.sheet)


if __name__ == "__main__":
    unittest.main()
