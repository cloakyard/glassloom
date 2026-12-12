"""Guard timing attribution and the macOS keyboard comparison against false positives."""
import copy
import json
from pathlib import Path
import re
import runpy
import unittest

import numpy as np
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
MENU = ROOT/"evidence/interaction/menu"
STUDY = MENU/"windows-startup"
STARTUP = runpy.run_path(str(ROOT/"scripts/verify-windows-menu-startup.py"))
TREE = runpy.run_path(str(ROOT/"scripts/verify-menu-tree.py"))
NATIVE = runpy.run_path(str(ROOT/"scripts/verify-menu-native-tree.py"))


class StartupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saved = json.loads((STUDY/"results.json").read_text())

    def test_reproduces_pairs_and_balances_order(self):
        self.assertEqual(STARTUP["grade"](STUDY, self.saved["windows"]), self.saved["summary"])
        for theme in ("light", "dark"):
            names = [name for t, _, mode, name in STARTUP["schedule"]() if theme == t and mode == "embedded"]
            self.assertEqual(sum("-1-embedded" in n for n in names), 2)
            self.assertEqual(sum("-2-embedded" in n for n in names), 2)

    def test_early_image_must_show_the_settled_root(self):
        before = MENU/"tree/windows/light"
        after = STUDY/"ui-automation/light"
        TREE["check_first_frame"](before, after)
        with self.assertRaisesRegex(AssertionError, "late first panel"):
            TREE["check_first_frame"](before, before)

    def test_mode_cannot_be_swapped(self):
        with self.assertRaisesRegex(AssertionError, "wrong bytecode path"):
            STARTUP["passes"](self.saved["windows"]["light/1-1-runtime"]["trace"], "embedded")

    def test_resize_must_recreate_resources(self):
        first = self.saved["windows"]["dark/2-1-embedded"]["trace"][:1]
        with self.assertRaisesRegex(AssertionError, "resize pass"):
            STARTUP["passes"](first, "embedded")

    def test_repeated_view_cannot_stand_in_for_resize(self):
        states = copy.deepcopy(self.saved["windows"]["light/1-2-embedded"]["observations"])
        states[-1]["size"] = [640, 340]
        with self.assertRaisesRegex(AssertionError, "window size"):
            STARTUP["check_window"](states)

    def test_first_readback_cannot_be_skipped(self):
        data = dict(input_us=20, samples=[[30, 50, 7000], [75, 100, 7100]])
        with self.assertRaisesRegex(AssertionError, "first panel"):
            STARTUP["first_visible"](data)

    def test_missing_band_is_never_a_visible_frame(self):
        with self.assertRaisesRegex(AssertionError, "first panel"):
            STARTUP["first_visible"](dict(input_us=10, samples=[[11, 20, None]]))

    def test_readback_must_follow_input(self):
        with self.assertRaisesRegex(AssertionError, "out of order"):
            STARTUP["first_visible"](dict(input_us=25, samples=[[11, 40, 7100]]))

    def test_trace_must_match_pixels(self):
        name = "dark/1-1-runtime"
        row = copy.deepcopy(self.saved["windows"][name])
        row["timing"]["cold"]["samples"][-1][-1] += 1
        with self.assertRaisesRegex(AssertionError, "readback"):
            STARTUP["grade_frames"](STUDY, name, row)


def image(path):
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"))


class NativeMenuTests(unittest.TestCase):
    def test_existing_native_focus_and_selection(self):
        for theme in ("light", "dark"):
            for source in ("swiftui", "gpui"):
                frame = image(MENU/theme/source/"skip.png")
                self.assertTrue(NATIVE["focus_ring"](frame, 180))
                self.assertFalse(NATIVE["focus_ring"](frame, 142))
                self.assertEqual(NATIVE["highlights"](frame, 2), [[136., 158., 116., 24.]])

    def test_blue_rows_are_separated_even_when_ancestors_are_selected(self):
        for theme in ("light", "dark"):
            for state, center in (("weight", 229), ("skip", 277)):
                frame = image(MENU/"tree/windows"/theme/f"{state}.png")
                rows = NATIVE["highlights"](frame, 1)
                self.assertEqual([y+h/2 for _, y, _, h in rows], [170, 229, center])

    def test_driver_and_grader_have_the_same_steps(self):
        source = (ROOT/"reference/interaction/MenuReplay.swift").read_text()
        before, tree = source.split('if ProcessInfo.processInfo.environment["GLASS_MENU_SUBMENUS"]')
        steps = re.findall(r'try await snap\("([^"]+)"\)', before+tree.split("} else {")[0])
        self.assertEqual(steps, NATIVE["STOPS"])

    def test_escape_preserves_the_single_selected_command(self):
        for stage in ("chosen", "reopen", "prefix", "cancel"):
            self.assertTrue(NATIVE["check_event"](dict(name=stage, actions=1, selection=7)))
            self.assertFalse(NATIVE["check_event"](dict(name=stage, actions=2, selection=7)))
            self.assertFalse(NATIVE["check_event"](dict(name=stage, actions=1, selection=6)))
        self.assertFalse(NATIVE["check_event"](dict(name="skip", actions=1, selection=7)))
