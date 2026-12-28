"""Exercise the same checks used by the live and recorded mixed-control replay."""
import copy
import json
from pathlib import Path
import runpy
import unittest

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT/"evidence/interaction/menu/mixed"
LATE = ROOT/"evidence/interaction/menu/late"
study = runpy.run_path(str(ROOT/"scripts/verify-glass-preparation.py"))


class PreparationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.light = json.loads((ARCHIVE/"light/results.json").read_text())

    def setUp(self):
        self.rows = copy.deepcopy(self.light["windows"])

    def grade(self):
        return study["grade"](ARCHIVE/"light", "light", self.rows)

    def test_starts_only_one_worker(self):
        trace = self.rows["x11-1/both"]["trace"]
        trace.insert(1, trace[0])
        with self.assertRaises(AssertionError):
            self.grade()

    def test_new_frame_after_idle_reallocates_only_the_backdrop(self):
        row = self.rows["x11-1/both"]
        row["release_idle_images"] = True
        trace = row["trace"]
        target = next(line for line in trace if line.startswith("glass-target "))
        for count in (0, 1, 2):
            for action in ("action menu", "action switch true"):
                with self.subTest(count=count, action=action):
                    index = trace.index(action)
                    row["trace"] = trace[:index] + [target] * count + trace[index:]
                    if count == 1 and action == "action switch true":
                        self.grade()
                    else:
                        with self.assertRaises(AssertionError):
                            self.grade()

    def test_reversing_paint_order_keeps_switch_first(self):
        trace = self.rows["x11-1/reverse"]["trace"]
        trace[1], trace[3] = trace[3], trace[1]
        with self.assertRaises(AssertionError):
            self.grade()

    def test_lazy_menu_compile_fails_even_with_correct_pixels(self):
        row = self.rows["x11-1/both"]
        row["trace"] = row["previous"]["trace"]
        with self.assertRaises(AssertionError):
            self.grade()

    def test_no_preparation_for_ineligible_controls(self):
        self.rows["x11-1/excluded"]["trace"] = ["glass-worker launch_us=1"]
        with self.assertRaisesRegex(AssertionError, "unexpected work"):
            self.grade()

    def test_paired_trigger_requires_the_correct_face_and_visible_ink(self):
        for theme, face, ink in (("dark", (70, 70, 72), (227, 227, 227)),
                                 ("light", (225, 225, 228), (34, 34, 35))):
            trigger = np.full((12, 30, 3), face, dtype=np.uint8)
            check = study["check_solid_trigger"]
            with self.assertRaisesRegex(AssertionError, "ink"):
                check(trigger, theme, 216)
            trigger[3:9, 8:11] = ink
            check(trigger, theme, 216)
            with self.assertRaisesRegex(AssertionError, "ink"):
                check(trigger, theme, 255)
            with self.assertRaisesRegex(AssertionError, "face"):
                check(trigger, "light" if theme == "dark" else "dark", 216)

    def test_a_missing_baseline_is_not_a_comparison(self):
        del self.rows["x11-1/reverse"]["previous"]
        with self.assertRaises(AssertionError):
            self.grade()

    def test_changed_pixels_cannot_pass_on_timing(self):
        row = self.rows["x11-1/both"]
        row["previous"]["hashes"]["held"] = row["hashes"]["rest"]
        with self.assertRaisesRegex(AssertionError, "settled pixels changed"):
            self.grade()

    def test_slower_runs_are_retained(self):
        self.rows["x11-1/both"]["events"]["menu_ms"] = 10000
        self.assertLess(self.grade()["x11"]["faster"], 4)

    def test_regrades_without_a_preceding_build(self):
        for row in self.rows.values():
            row.pop("previous", None)
        self.assertEqual(self.grade()["wayland"]["pairs"], 0)


class LatePreparationTests(unittest.TestCase):
    def setUp(self):
        self.rows = json.loads((LATE/"light/results.json").read_text())["windows"]

    def grade(self):
        return study["grade"](LATE/"light", "light", self.rows, study["LATE"])

    def test_repeated_reveal_cannot_schedule_another_worker(self):
        trace = self.rows["x11-1/reveal"]["trace"]
        trace.insert(trace.index("glass-ready true"), "glass-worker launch_us=12")
        with self.assertRaises(AssertionError):
            self.grade()

    def test_live_target_cannot_defer_compilation_until_menu_input(self):
        row = self.rows["x11-1/after-switch"]
        row["trace"] = row["previous"]["trace"]
        with self.assertRaises(AssertionError):
            self.grade()

    def test_existing_menu_pipeline_is_enough_for_a_switch(self):
        trace = self.rows["x11-1/after-menu"]["trace"]
        trace.insert(-1, "glass-pipeline ordinary=false build_us=30000")
        with self.assertRaises(AssertionError):
            self.grade()

    def test_reveal_must_be_visible_and_repeatable(self):
        path = LATE/"light/x11-1-reveal.png"
        names = study["states"]("reveal")
        frames = dict(zip(names, np.vsplit(study["read"](path), len(names)), strict=True))
        for name in ("added", "again"):
            with self.subTest(name=name), self.assertRaises(AssertionError):
                study["check_pixels"]({**frames, name: frames["removed"]}, "reveal", 1, "light")

    def test_immediate_input_is_measured_separately(self):
        row = self.rows["x11-1/immediate"]
        row["events"]["menu_ms"] = 5000
        summary = self.grade()
        self.assertEqual(summary["immediate"]["pairs"], 4)
        self.assertEqual(summary["x11"]["pairs"], 4)
        self.assertLess(summary["immediate"]["faster"], 4)

    def test_preparation_cannot_finish_before_the_worker_starts(self):
        self.rows["x11-1/immediate"]["events"]["prepared_before_press"] = 3
        with self.assertRaises(AssertionError):
            self.grade()
