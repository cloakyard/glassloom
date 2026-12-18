"""A late native draw can leave all toolbar capsules empty on mouse-up."""
from pathlib import Path
import runpy
import shutil
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image


EDGE = runpy.run_path(str(Path(__file__).with_name("verify-toolbar-edge.py")))


RECORD = runpy.run_path(str(Path(__file__).with_name("record-toolbar-edge.py")))


class ToolbarRelease(unittest.TestCase):
    def test_only_stale_native_release_geometry_gets_one_new_capture(self):
        with tempfile.TemporaryDirectory() as tmp, patch("time.sleep"):
            folder = Path(tmp)
            for native, logged, expected in [(True, 540, 2), (False, 540, 1), (True, 514, 1)]:
                attempts = []

                def capture(step):
                    if step == "release-2":
                        attempts.append(step)
                    width = 514 if step == "release-2" and len(attempts) == 1 else 540
                    (folder / "app.log").write_text(f"edge {logged} idle Previous Next\n")
                    Image.new("RGB", (width, 2)).save(folder / f"{step}.png")

                RECORD["replay"](folder, lambda *_: None, capture, -1, native=native)
                self.assertEqual(len(attempts), expected)
                row = next(r for r in EDGE["read"](folder / "trace.json") if r["step"] == "release-2")
                if expected == 2:
                    self.assertEqual((row["actual"], row["before"]["actual"]), (540, 514))
                    with Image.open(folder / "release-2-before.png") as prior:
                        self.assertEqual(prior.width, 514)
                else:
                    self.assertEqual(row["actual"], 514)
                    self.assertNotIn("before", row)

    def test_empty_icons_are_recorded_on_release_but_fail_after_settling(self):
        source = EDGE["ROOT"] / "timing/swiftui/edge"
        frames = EDGE["native"](source)
        self.assertEqual(frames["release-2"]["centers"], [])
        self.assertEqual(len(frames["settled-2"]["centers"]), 6)
        # Same client width and installed commands. Only the image changes.
        with tempfile.TemporaryDirectory() as tmp:
            run = shutil.copytree(source, Path(tmp) / "edge")
            shutil.copyfile(run / "release-2.png", run / "settled-2.png")
            with self.assertRaisesRegex(AssertionError, "settled-2"):
                EDGE["native"](run)
