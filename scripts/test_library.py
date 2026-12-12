"""A readable label, a correct tree and a second window must describe the same capture."""
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest

study = runpy.run_path(str(Path(__file__).with_name("verify-library.py")))
source = study["ARCHIVE"]/"light/gpui"


class LinuxLibraryFocusTests(unittest.TestCase):
    def setUp(self):
        path = study["ARCHIVE"]/"linux/light/x11-1/observations.json"
        self.states = json.loads(path.read_text())["states"]
        self.by_name = {s["state"]: s for s in self.states}

    def test_new_runs_require_a_named_tree_after_filtering(self):
        study["check_linux_focus"](self.states, before_label=True)
        with self.assertRaisesRegex(AssertionError, "Places"):
            study["check_linux_focus"](self.states)
        self.by_name["tab"]["focusedName"] = ["Places"]
        study["check_linux_focus"](self.states)

    def test_tree_name_does_not_replace_selected_row_after_close(self):
        self.by_name["tab"]["focusedName"] = ["Places"]
        self.by_name["restored"]["focusedName"] = ["Places"]
        with self.assertRaisesRegex(AssertionError, "restored"):
            study["check_linux_focus"](self.states)

    def test_unavailable_previous_needs_both_flags_cleared(self):
        folder = study["ARCHIVE"] / "linux/light/x11-1"
        with TemporaryDirectory() as temp:
            path = Path(temp)
            for file in folder.glob("*.png"):
                (path/file.name).symlink_to(file)
            (path/"vulkan.txt").write_text("llvmpipe")
            self.by_name["tab"]["focusedName"] = ["Places"]
            for row in self.states:
                for control in row["buttons"].values():
                    control["enabled"] = control["sensitive"] = "click" in control["actions"]

            def grade():
                (path/"observations.json").write_text(json.dumps(
                    dict(backend="x11", appearance="light", states=self.states)))
                return study["grade"](path, "light", "x11-1")

            self.assertEqual(grade()["disabled_enabled_flags"], 0)
            previous = self.by_name["wide"]["buttons"]["Previous"]
            for flag in ("enabled", "sensitive"):
                previous[flag] = True
                with self.assertRaisesRegex(AssertionError, "Previous"):
                    grade()
                previous[flag] = False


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
