"""Negative controls for the registered glassEffect replay."""
from pathlib import Path
import runpy
import unittest

import numpy as np

study = runpy.run_path(str(Path(__file__).with_name("verify-glass-effect.py")))
from fixture import capsule_masks
from glass_replay import check_capsule


class GlassEffect(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.frames = study["unpack"](study["PROOF"] / "metal")
        cls.folder = study["EVIDENCE"] / "macos"

    def check(self, damage=None):
        def readback(theme, contrast, chart, style):
            frame = self.frames[f"{theme}-standard-{chart}-{style}"].copy()
            if damage and chart == "backdrop-shifted":
                damage(frame)
            return frame
        return check_capsule(self.folder, None, "regular", "light", readback=readback)

    def test_bad_regions(self):
        scores = self.check()
        self.assertEqual(len(scores), 3)
        for name in ("interior", "rim", "shoulders"):
            def damage(frame):
                _, masks = capsule_masks(frame, 96, scale=2, shoulders=True)
                frame[masks[name]] = 0
            with self.subTest(name=name), self.assertRaises(AssertionError):
                self.check(damage)

    def test_wrong_material(self):
        frame = self.frames["light-standard-backdrop-shifted-clear"]
        with self.assertRaises(AssertionError):
            self.check(lambda draw: np.copyto(draw, frame))

    def test_unmatched_reference(self):
        spec, _, _, folder, _, name = next(study["study"]("web-glass")["cases"]())
        data = study["read"](folder / "conditions.json")[name + ".png"]
        check = study["reference"]
        check(spec, data)
        for key, wrong in (("applicationActive", False), ("scale", 1), ("keyWindow", False),
                           ("increaseContrast", True), ("reduceTransparency", True),
                           ("reduceMotion", True), ("os", "Version 26.0")):
            with self.subTest(key=key), self.assertRaises(AssertionError):
                check(spec, {**data, key: wrong})
