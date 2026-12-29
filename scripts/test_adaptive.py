"""Regression checks for selection, coordinates and input after a resize."""
import json
from pathlib import Path
import runpy
import unittest

import numpy as np
from PIL import Image

study = runpy.run_path(str(Path(__file__).with_name("verify-adaptive.py")))
ROOT = study["REFERENCE"]


class AdaptiveTest(unittest.TestCase):
    def frame(self, name):
        with Image.open(ROOT/"light/swiftui"/(name+".png")) as source:
            return np.array(source.convert("RGB"), dtype=np.int16)

    def test_rejected_option_must_not_remain_visible(self):
        image = self.frame("narrow")
        image[100:120, 790:800] = self.frame("exact")[100:120, 790:800]
        with self.assertRaises(AssertionError):
            study["geometry"](image, 2, "narrow", "light")

    def test_coordinates_and_physical_rule_are_checked_independently(self):
        for y in [236, 256, 276, 308]:
            image = self.frame("roomy")
            image[y*2:y*2+2] = np.roll(image[y*2:y*2+2], 1, axis=1)
            with self.subTest(y=y), self.assertRaises(AssertionError):
                study["geometry"](image, 2, "roomy", "light")
        image = self.frame("roomy")
        image[617] = image[616]
        with self.assertRaises(AssertionError):
            study["geometry"](image, 2, "roomy", "light")

    def test_an_extra_hit_must_fail_even_if_pixels_match(self):
        data = json.loads((ROOT/"results.json").read_text())["light"]
        data["gpui"]["hits"].insert(11, "width-wide")
        with self.assertRaises(AssertionError):
            study["compare"](data["swiftui"], data["gpui"], 2)


class AdaptiveEditorsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.study = runpy.run_path(str(Path(__file__).with_name("verify-adaptive-editors.py")))

    def test_hidden_builder_and_excess_profile_switch_fail(self):
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as tmp:
            log = Path(tmp) / "fields.log"
            original = (self.study["recorded"] / "windows" / log.name).read_text()
            for extra in ("build column", "profile Desktop"):
                log.write_text(original + extra + "\n")
                with self.subTest(extra=extra), self.assertRaises(AssertionError):
                    self.study["builders"](log, False, True)

    def test_focus_bounds_order_and_values_are_checked_after_reflow(self):
        from tempfile import TemporaryDirectory
        import shutil

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(self.study["recorded"], root, dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns("*.png"))
            path = root / "linux/fields.json"
            original = path.read_text()
            for key, bad in (("bounds", [46, 144, 168, 24]), ("focused", False),
                             ("name", "Enter city"), ("value", "")):
                data = json.loads(original)
                data["states"][3]["controls"][0][key] = bad
                path.write_text(json.dumps(data))
                with self.subTest(key=key), self.assertRaises(AssertionError):
                    self.study["editors"](root)
