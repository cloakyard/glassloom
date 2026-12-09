"""Regressions that a single average rim error can conceal."""
from pathlib import Path
import runpy
import tempfile
import unittest

from PIL import Image

study = runpy.run_path(str(Path(__file__).with_name("verify-bitmap-refraction.py")))
archive = study["ARCHIVE"]


class RefractionTests(unittest.TestCase):
    def test_original_bitmap_cannot_pass_as_an_improvement(self):
        old = study["FIXTURES"] / "images"
        with self.assertRaises(AssertionError):
            study["bitmap"](old, old, "light", "gpui", 2)

    def test_clear_endpoint_must_retain_its_pixels(self):
        source = archive / "strengths"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root/"before").symlink_to(source/"before")
            folder = root/"after/light/gpui"
            folder.mkdir(parents=True)
            (folder.parent/"swiftui").symlink_to(source/"after/light/swiftui")
            for path in (source/"after/light/gpui").iterdir():
                if path.name != "clear.png":
                    (folder/path.name).symlink_to(path)
                    continue
                with Image.open(path) as image:
                    image.putpixel((920, 600), 0)
                    image.save(folder/path.name)
            with self.assertRaises(AssertionError):
                study["compare_strengths"](root, "light")

    def test_linux_quarter_strength_must_match_the_right_mac_frame(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)/"x11-1"
            folder.mkdir()
            for state in study["STOPS"]:
                source = "glass" if state == "quarter" else state
                (folder/f"strength-{state}.png").symlink_to(
                    archive/"strengths/linux/light/x11-1"/f"strength-{source}.png")
            with self.assertRaisesRegex(AssertionError, "quarter"):
                study["linux_strengths"](folder.parent, archive/"strengths/after", "light")
