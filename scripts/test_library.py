"""A readable label, a correct tree and a second window must describe the same capture."""
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest

study = runpy.run_path(str(Path(__file__).with_name("verify-library.py")))
source = study["ARCHIVE"]/"light/gpui"


class LibraryWindowTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name)
        for file in source.glob("*.png"):
            (self.path/file.name).symlink_to(file)
        for name in ("readback.json", "observations.json"):
            (self.path/name).write_bytes((source/name).read_bytes())

    def grade(self):
        return study["grade"](self.path, "light", "gpui", require_readback=True)

    def test_second_window_must_have_its_own_identity(self):
        path = self.path/"observations.json"
        info = json.loads(path.read_text())
        second = next(s for s in info["states"] if s["state"] == "second")
        second["window"] = info["states"][0]["window"]
        path.write_text(json.dumps(info))
        with self.assertRaisesRegex(AssertionError, "window identity"):
            self.grade()

    def test_reusing_a_different_frame_after_close_fails(self):
        restored = self.path/"restored.png"
        restored.unlink()
        restored.symlink_to(source/"narrow.png")
        with self.assertRaisesRegex(AssertionError, "another image"):
            self.grade()

    def test_accurate_tree_cannot_hide_wrong_visible_text(self):
        path = self.path/"readback.json"
        readback = json.loads(path.read_text())
        readback["second"]["lines"][1] = "1 place"
        path.write_text(json.dumps(readback))
        with self.assertRaisesRegex(AssertionError, "4 places"):
            self.grade()

    def test_titlebar_offset_is_detected_even_if_resize_is_stable(self):
        report = json.loads((study["ARCHIVE"]/"results.json").read_text())["light"]
        for center in report["gpui"]["toolbar_centers_from_right_top_pt"]:
            center[1] += 32
        with self.assertRaisesRegex(AssertionError, "toolbar vertical alignment"):
            study["compare"](report["gpui"], report["swiftui"])
