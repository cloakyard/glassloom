"""Guard the stepped motion study against correct final values paired with wrong frames."""
import json
from pathlib import Path
import runpy
import shutil
import tempfile
import unittest

from PIL import Image

scripts = Path(__file__).resolve().parent
evidence = scripts.parent/"evidence/interaction/slider"
dispatch = runpy.run_path(str(scripts/"verify-slider-dispatch.py"))
stepped = runpy.run_path(str(scripts/"verify-stepped-swiftui.py"))


class SteppedTraceTests(unittest.TestCase):
    def test_double_buffer_requires_travel_between_steps_on_current_runs(self):
        source = evidence/"stepped/first/light/smooth-double"
        stepped["recording"](source, "light", "smooth-double", legacy=True)
        with self.assertRaisesRegex(AssertionError, "missing intermediate centers"):
            stepped["recording"](source, "light", "smooth-double")

    def test_interrupted_hold_cannot_pass_on_its_final_still(self):
        folder = evidence.parent/"apple-27/slider-pacing/interrupted/after"
        with self.assertRaisesRegex(AssertionError, "drag-1.*unsettled frame.*sample age ms"):
            stepped["recording"](folder, "dark", "smooth-double")

    def test_changed_step_rejected_even_with_correct_release(self):
        source = evidence/"stepped/first/light/smooth"
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            shutil.copytree(source, folder, dirs_exist_ok=True)
            info = json.loads((folder/"timeline.json").read_text())
            info["edits"][7] += 1
            (folder/"timeline.json").write_text(json.dumps(info))
            with self.assertRaisesRegex(AssertionError, "off-grid or missing edit"):
                stepped["recording"](folder, "light", "smooth")

    def test_tag_from_previous_step_cannot_explain_target_pixels(self):
        folder = evidence/"dispatch/early/light/x11"
        with dispatch["windows"](folder) as unpacked:
            # The first image has the preceding step. Paste only its tag onto the
            # second image, whose thumb is already at the endpoint.
            with Image.open(unpacked/"0-0.png") as old, Image.open(unpacked/"0-1.png") as target:
                target.paste(old.crop((4, 4, 148, 12)), (4, 4))
                target.save(unpacked/"0-1.png")
            with self.assertRaisesRegex(AssertionError, "tag disagrees with thumb pixels"):
                dispatch["grade"](unpacked, "x11", "light", "early")

    def test_overlapping_readback_cannot_establish_compositor_delay(self):
        stage = dispatch["miss_stage"]
        self.assertEqual(stage(10, 30, 12, 13, 20), "readback overlaps input or paint")
        self.assertEqual(stage(21, 30, 12, 13, 20), "older image after target paint")
        self.assertEqual(stage(1, 10, 12, 13, 20), "input pending throughout readback")
