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
