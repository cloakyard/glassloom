"""Clear reflection evidence must distinguish real improvement from a bad pairing."""
from pathlib import Path
import json
import runpy
import shutil
import tempfile
import unittest

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
grade = runpy.run_path(str(ROOT/"scripts/verify-clear-rim.py"))["measure"]


class ClearRim(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name)/"light"
        shutil.copytree(ROOT/"evidence/macos/clear-rim/light", self.path)

    def test_rejects_the_previous_rim(self):
        shutil.copyfile(self.path/"steps-before.png", self.path/"steps-after.png")
        with self.assertRaises(AssertionError):
            grade(self.path, "light")

    def test_rejects_a_different_native_reference(self):
        shutil.copyfile(self.path/"ramp-swiftui.png", self.path/"steps-previous-swiftui.png")
        with self.assertRaises(AssertionError):
            grade(self.path, "light")

    def test_ignores_foreground_label(self):
        reference = grade(self.path, "light")
        path = self.path/"steps-after.png"
        with Image.open(path) as image:
            pixels = np.array(image)
        pixels[80:112, 200:344] = 255
        Image.fromarray(pixels).save(path)
        self.assertEqual(grade(self.path, "light"), reference)

    def test_rejects_focus_loss(self):
        path = self.path/"conditions.json"
        data = json.loads(path.read_text())
        data["conditions"]["keyWindow"] = False
        path.write_text(json.dumps(data))
        with self.assertRaises(AssertionError):
            grade(self.path, "light")

    def test_rejects_a_changed_regular_control(self):
        path = self.path/"conditions.json"
        data = json.loads(path.read_text())
        data["controls_sha256"]["strength-050"][0] = "0"*64
        path.write_text(json.dumps(data))
        with self.assertRaises(AssertionError):
            grade(self.path, "light")
