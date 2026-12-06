"""Exercise the slider graders with known bad captures and interrupted input."""
import json
import runpy
import shutil
import tempfile
import unittest
from pathlib import Path

scripts = Path(__file__).resolve().parent
evidence = scripts.parent/"evidence/interaction/slider"
linux = runpy.run_path(str(scripts/"verify-slider-linux.py"))
mac = runpy.run_path(str(scripts/"verify-slider.py"))


class TrackingTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)/"both"
        shutil.copytree(evidence/"tracking/first/light/both", self.path)
        self.check = runpy.run_path(str(scripts/"verify-slider-tracking.py"))["checked"]

    def test_correct_value_but_stale_still(self):
        shutil.copyfile(evidence/"tracking/before/light/both/settled.png", self.path/"settled.png")
        with self.assertRaisesRegex(AssertionError, "Stale final still"):
            self.check(self.path, "light", "both")

    def test_double_buffer_must_decline_extra_requests(self):
        trace = self.path/"timeline.json"
        data = json.loads(trace.read_text())
        for field, value, error in [("declined", 0, "Unexpected request policy"),
                                    ("changes", 46, "Missing or repeated edits")]:
            with self.subTest(field=field):
                trace.write_text(json.dumps({**data, field: value}))
                with self.assertRaisesRegex(AssertionError, error):
                    self.check(self.path, "light", "both")


class SliderTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)/"wayland-2"
        shutil.copytree(evidence/"linux/light/wayland-2", self.path)

    def check_pointer(self):
        return linux["pointer_steps"](self.path, "wayland", 2)

    def test_wayland_hand_is_not_the_white_thumb(self):
        frames = self.check_pointer()["frames"]
        self.assertLess(frames["return"]["upper_white_area_pt2"], 10)
        self.assertGreater(frames["escape"]["upper_white_area_pt2"], 80)

    def test_stuck_lens_after_escape(self):
        shutil.copyfile(self.path/"return.png", self.path/"escape.png")
        with self.assertRaises(AssertionError):
            self.check_pointer()

    def test_stale_frame_after_release(self):
        shutil.copyfile(self.path/"late-up.png", self.path/"release.png")
        with self.assertRaises(AssertionError):
            self.check_pointer()

    def test_late_move_must_not_edit_even_if_final_value_matches(self):
        trace = self.path/"pointer.json"
        report = json.loads(trace.read_text())
        next(e for e in report["events"] if e["event"] == "late-move")["value"] = 80
        trace.write_text(json.dumps(report))
        with self.assertRaises(AssertionError):
            self.check_pointer()

    def test_mac_rejects_a_single_phase_regression(self):
        report = json.loads((evidence/"macos/slider.json").read_text())
        current = report["interior_mae"]
        previous = report["previous_interior_mae"]
        mac["verify_lens"](current, previous)
        for phase in previous:
            with self.subTest(phase=phase), self.assertRaises(AssertionError):
                mac["verify_lens"]({**current, phase: previous[phase]}, previous)

    def test_linux_rejects_a_held_thumb_substituted_for_recoil(self):
        for index in (2, 3):
            shutil.copyfile(self.path/"left-4.png", self.path/f"left-{index}.png")
        with self.assertRaisesRegex(AssertionError, "missing recoil"):
            linux["motion"](self.path, 2)

    def test_linux_rejects_late_captures(self):
        path = self.path/"motion.json"
        trace = json.loads(path.read_text())
        trace["samples"][0]["shots"][0] = [400, 460]
        path.write_text(json.dumps(trace))
        with self.assertRaises(AssertionError):
            linux["motion"](self.path, 2)

    def test_mac_rejects_an_instant_release_despite_correct_endpoint(self):
        grading = runpy.run_path(str(scripts/"verify-slider-motion.py"))
        runs = [grading["Recording"](evidence/"motion/light"/app, "light") for app in ("swiftui", "gpui")]
        gpui = runs[1]
        start = gpui.events["release"][0]
        gpui.width[(gpui.times >= start) & (gpui.times < start + 200)] = 19
        with self.assertRaisesRegex(AssertionError, "snapped"):
            grading["score"](runs)

    def test_mac_rejects_a_missing_reversal(self):
        grading = runpy.run_path(str(scripts/"verify-slider-motion.py"))
        shutil.copy(evidence/"motion/dark/gpui/timeline.json", self.path)
        shutil.copy(evidence/"motion/dark/gpui/frames.webp", self.path)
        path = self.path/"timeline.json"
        timeline = json.loads(path.read_text())
        timeline["events"][5]["to"] = 216
        path.write_text(json.dumps(timeline))
        with self.assertRaises(AssertionError):
            grading["Recording"](self.path, "dark")
