"""Keep first-open timing separate from pixel equivalence and worker completion."""
import copy
from pathlib import Path
import runpy
import unittest


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT/"evidence/interaction/menu/first-open"
study = runpy.run_path(str(ROOT/"scripts/verify-menu-open.py"))


class MenuOpeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = study["menu"]["read"](ARCHIVE/"light.json")
        cls.reference = {s: study["menu"]["frame"](ARCHIVE, f"light-1-{s}") for s in study["STATES"]}

    def setUp(self):
        self.row = copy.deepcopy(self.report["runs"]["1/x11-1"]["prepared"])

    def check(self):
        return study["check_run"](self.row, "prepared", 1, self.reference)

    def test_input_may_beat_the_worker_but_cannot_compile_twice(self):
        self.row["trace"] = [
            "glass-worker launch_us=23", "glass-ready false", "glass-target 360x340 direct=true",
            "glass-pipeline ordinary=true build_us=230000", "glass-prepared 16x16 submit_us=430000",
        ]
        self.assertFalse(self.check())
        self.row["trace"].append("glass-pipeline ordinary=true build_us=240000")
        with self.assertRaisesRegex(AssertionError, "one surface pipeline"):
            self.check()

    def test_changed_trigger_alone_does_not_count_as_an_open_panel(self):
        self.row["timing"]["opened"] = self.row["timing"]["rest"]
        with self.assertRaisesRegex(AssertionError, "first opened"):
            self.check()

    def test_ready_requires_the_worker_to_have_submitted(self):
        self.row["trace"] = [
            "glass-worker launch_us=23", "glass-pipeline ordinary=true build_us=230000",
            "glass-ready true", "glass-prepared 16x16 submit_us=430000", "glass-target 360x340 direct=true",
        ]
        with self.assertRaises(AssertionError):
            self.check()

    def test_wrong_appearance_pair_kept_separate(self):
        early = ARCHIVE/"early-trigger"
        frame = study["menu"]["frame"]
        for mode in study["MODES"]:
            folder = early/mode
            reference = {s: frame(ARCHIVE, f"dark-1-{s}") for s in study["STATES"]}
            if mode == "cold":
                reference["rest"] = self.reference["rest"]
            row = dict(frames={s: study["digest"](frame(folder, s)) for s in study["STATES"]},
                       timing=study["menu"]["read"](folder/"open.json")["timing"],
                       trace=[line for line in (folder/"window.log").read_text().splitlines()
                              if line.startswith("glass-")])
            self.assertFalse(study["check_run"](row, mode, 1, reference))
            self.assertEqual(study["white_trigger"](frame(folder, "rest"), 1), mode == "prepared")

    def test_unchanged_panel_does_not_excuse_changed_window_pixels(self):
        self.row["frames"]["selected"] = self.row["frames"]["rest"]
        with self.assertRaisesRegex(AssertionError, "settled pixels"):
            self.check()

    def test_sample_must_follow_action(self):
        self.row["timing"]["first_changed_ms"] = 0
        with self.assertRaises(AssertionError):
            self.check()

    def test_both_modes_required_on_each_desktop(self):
        runs = copy.deepcopy(self.report["runs"])
        del runs["1/wayland-2"]["cold"]
        with self.assertRaises(AssertionError):
            study["grade"](ARCHIVE, "light", runs)

    def test_both_appearances_regrade(self):
        for theme in ("light", "dark"):
            report = study["menu"]["read"](ARCHIVE/f"{theme}.json")
            self.assertEqual(study["grade"](ARCHIVE, theme, report["runs"]), report["summary"])
