"""A correct final screenshot cannot excuse a misplaced crop or a missing material."""
from pathlib import Path
import runpy
import shutil
import tempfile
import unittest

from PIL import Image

scripts = Path(__file__).resolve().parent
verify = runpy.run_path(str(scripts/"verify-images.py"))
evidence = verify["REFERENCE"]


class BitmapTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        shutil.copytree(evidence/"linux/light/x11-2", self.path, dirs_exist_ok=True)

    def patch_tile(self, state, tile, source_state, source_tile):
        def box(key):
            x, y, w, h = verify["TILES"][key]
            return (2*x, 2*y, 2*(x+w), 2*(y+h))
        with Image.open(self.path/(source_state+".png")) as img:
            patch = img.crop(box(source_tile))
        path = self.path/(state+".png")
        with Image.open(path) as img:
            updated = img.convert("RGB")
        updated.paste(patch.convert("RGB"), box(tile))
        updated.save(path)

    def test_asset_density_changes_intrinsic_extent(self):
        self.patch_tile("start", "retina", "start", "original")
        with self.assertRaisesRegex(AssertionError, "retina"):
            verify["inspect"](self.path, 2, "light")

    def test_correct_frame_with_wrong_source_crop_fails(self):
        self.patch_tile("end", "tall_fill", "start", "tall_fill")
        with self.assertRaisesRegex(AssertionError, "wrong source crop"):
            verify["inspect"](self.path, 2, "light")

    def test_clipped_fills_cannot_pass_as_overflow(self):
        shutil.copyfile(self.path/"center.png", self.path/"overflow.png")
        with self.assertRaisesRegex(AssertionError, "tall_fill"):
            verify["inspect"](self.path, 2, "light")

    def test_half_opacity_preserves_the_source_alpha_mask(self):
        self.patch_tile("center", "half_template", "center", "template")
        with self.assertRaisesRegex(AssertionError, "half_template"):
            verify["inspect"](self.path, 2, "light")

    def test_missing_glass_over_correct_bitmap_fails(self):
        shutil.copyfile(self.path/"center.png", self.path/"glass.png")
        native = verify["inspect"](evidence/"light/swiftui", 2, "light")
        trial = verify["inspect"](self.path, 2, "light")
        with self.assertRaisesRegex(AssertionError, "missing glass"):
            verify["compare"](native, trial, 2)
