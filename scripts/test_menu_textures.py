"""Regression checks for textured hosts, closed backgrounds and panel tint."""
import json
from pathlib import Path
import runpy
import shutil
import tempfile
import unittest

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT/"evidence/interaction/menu/textures"
MAC = STUDY/"macos"
TOOLS = runpy.run_path(str(ROOT/"scripts/verify-menu-textures.py"))


class MenuTextures(unittest.TestCase):
    def test_native_references_and_improvement_on_photo_and_text(self):
        before, after = (json.loads((MAC/key/"results.json").read_text())
                         for key in ("before", "after"))
        with self.assertRaisesRegex(ValueError, "coffee material mismatch"):
            TOOLS["check_default"](before)
        TOOLS["check_default"](after)
        for theme in ("light", "dark"):
            for name in TOOLS["ORDER"]:
                rel = f"{theme}/swiftui/{name}.png"
                np.testing.assert_array_equal(TOOLS["rgb"](MAC/"before"/rel),
                                              TOOLS["rgb"](MAC/"after"/rel))
            for scene in ("coffee", "text"):
                old, new = [r[theme]["errors"][scene] for r in (before, after)]
                self.assertLess(new["face"], old["face"])
                self.assertLess(new["panel"], old["panel"])
            for scene in ("stripes", "shift"):
                self.assertEqual(before[theme]["errors"][scene], after[theme]["errors"][scene])

    def test_stale_scenes_cannot_pass(self):
        src = MAC/"before/light/gpui"
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)/"gpui"
            shutil.copytree(src, folder)
            for target, wrong, reason in [
                ("closed-shift", "closed-stripes", "wrong background"),
                ("open-coffee", "closed-coffee", "missing panel"),
                ("dismiss-coffee", "open-coffee", "stale dismissal"),
                ("open-text", "open-coffee", "stale host"),
            ]:
                with self.subTest(target=target):
                    shutil.copyfile(src/f"{wrong}.png", folder/f"{target}.png")
                    with self.assertRaisesRegex(ValueError, reason):
                        TOOLS["read"](folder, "light", True)
                    shutil.copyfile(src/f"{target}.png", folder/f"{target}.png")

    def test_live_host_color_check_keeps_unconverted_menu_pixels(self):
        from PIL import ImageCms
        card = TOOLS["source"]("coffee", "light", 2)
        original = card.copy()
        profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        checked = TOOLS["bare_host"](card, profile)
        np.testing.assert_array_equal(checked, original)
        self.assertEqual(checked.dtype, np.int16)
        np.testing.assert_array_equal(card, original)
        self.assertIs(TOOLS["bare_host"](card, None), card)

    def test_mixed_display_profiles_are_rejected_before_scoring(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)/"gpui"
            shutil.copytree(MAC/"before/light/gpui", folder)
            frame = folder/"open-coffee.png"
            with Image.open(frame) as image:
                changed = image.copy()
            changed.save(frame, icc_profile=b"changed profile")
            with self.assertRaisesRegex(ValueError, "changed display profile"):
                TOOLS["read"](folder, "light", True)

    def test_must_not_grade_reduced_captures_as_live_refraction(self):
        with self.assertRaisesRegex(ValueError, "unexpected scale"):
            TOOLS["read"](MAC/"before/dark/swiftui", "dark", False)

    def test_source_shifts_by_seven_points_at_both_scales(self):
        for scale in (1, 2):
            stripes, shift = (TOOLS["source"](k, "dark", scale) for k in ("stripes", "shift"))
            np.testing.assert_array_equal(stripes[:, 7*scale:], shift[:, :-7*scale])
            self.assertGreater(TOOLS["mae"](stripes, shift), 20)

    def test_rim_and_text_free_strip_have_independent_masks(self):
        for scale in (1, 2):
            native = np.zeros((165*scale, 157*scale, 3), dtype=np.int16)
            frame = native.copy()
            frame[:scale, 30*scale:100*scale] = 255
            scores = TOOLS["metrics"](native, frame, scale)
            self.assertGreater(scores["rim"], 0)
            self.assertEqual(scores["face"], 0)
            self.assertEqual(scores["corners"], 0)
            frame = native.copy()
            frame[9*scale:123*scale, 117*scale:129*scale] = 14
            scores = TOOLS["metrics"](native, frame, scale)
            self.assertEqual(scores["face"], 14)
            self.assertEqual(scores["rim"], 0)

    def test_shared_surface_preserves_all_frames_and_settled_commands(self):
        tree = runpy.run_path(str(ROOT/"scripts/verify-menu-tree.py"))
        baseline = STUDY.parent
        for theme in ("light", "dark"):
            for mode in ("solid", "live"):
                solid = mode == "solid"
                atlas = baseline/("finish/linux" if solid else "tree/previews/linux")/theme
                for desktop in tree["DESKTOPS"]:
                    filename = f"{desktop}.json"
                    original = json.loads((atlas/filename).read_text())
                    replay = json.loads((STUDY/"linux"/mode/theme/filename).read_text())
                    tree["grade"](atlas, desktop, theme, replay, previews=True,
                                  opaque=solid, solid_trigger=solid)
                    for name, step in original["steps"].items():
                        # The first AT-SPI sample can arrive on either side of
                        # the preview delay. Preserve both early observations.
                        actual = replay["steps"][name].copy()
                        expected = step.copy()
                        actual.pop("early", None)
                        expected.pop("early", None)
                        self.assertEqual(actual, expected, (theme, mode, desktop, name))

    def test_initial_x11_frame_precedes_the_dark_appearance(self):
        tree = runpy.run_path(str(ROOT/"scripts/verify-menu-tree.py"))
        initial, repeat = (TOOLS["rgb"](STUDY/f"linux/dark-x11-1-{name}.png")
                           for name in ("initial", "repeat"))
        tree["check_trigger"](initial, 96, 1, "light", False)
        with self.assertRaisesRegex(AssertionError, "trigger fill"):
            tree["check_trigger"](initial, 96, 1, "dark", False)
        tree["check_trigger"](repeat, 96, 1, "dark", False)
        atlas = TOOLS["rgb"](STUDY.parent/"finish/linux/dark/x11-1.png")
        np.testing.assert_array_equal(repeat, atlas[:340])
