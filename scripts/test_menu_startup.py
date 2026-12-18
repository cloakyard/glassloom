"""Guard timing attribution and the macOS keyboard comparison against false positives."""
import copy
import json
from pathlib import Path
import runpy
from shutil import copytree
from tempfile import TemporaryDirectory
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

    def test_preview_is_not_an_entered_child(self):
        folder = MENU/"tree/previews/macos/after"
        for theme in ("light", "dark"):
            report = NATIVE["compare"](folder, theme, reduced=True)["stages"]
            for name, panels, depth in (("style", 2, 0), ("child", 2, 1), ("weight", 3, 1),
                                        ("grandchild", 3, 2), ("back", 2, 1)):
                self.assertEqual(report[name]["panels"], [panels, panels])
                self.assertEqual(len(report[name]["gpui_parents_pt"]), depth)
                self.assertEqual(report[name]["differences"], [])
            self.assertIn("highlight geometry", report["prefix"]["differences"])

    def test_quartz_replay_completes_both_keyboard_paths(self):
        for theme in ("light", "dark"):
            run = NATIVE["compare"](MENU/"tree/previews/macos/quartz", theme, reduced=True)
            self.assertEqual(run["typing"], "quartz")
            self.assertEqual(run["matching_stops"], 14)
            self.assertEqual(run["stages"]["prefix"]["gpui_boxes_pt"], [[98, 206, 147, 24]])

    def test_layout_error_against_the_same_native_panel_pixels(self):
        root = MENU/"tree/previews/macos"
        for theme, expected in (("light", [45.74, 14.66]), ("dark", [54.45, 34.53])):
            _, native = NATIVE["load"](root/"after"/theme/"swiftui", theme, reduced=True)
            errors = []
            for phase in ("before", "after"):
                _, frames = NATIVE["load"](root/phase/theme/"gpui", theme, True, phase == "before")
                stops = []
                for name in NATIVE["STOPS"]:
                    if name in NATIVE["CLOSED"]:
                        continue
                    # Keep the same SwiftUI mask even when GPUI misses a panel.
                    target = native[name][107:]
                    changed = np.abs(target-native["rest"][107:]).max(axis=2) > 45
                    stops.append(np.abs(target-frames[name][107:])[changed].mean())
                errors.append(round(float(np.mean(stops)), 2))
            self.assertEqual(errors, expected)

    def test_divider_cannot_extend_a_neutral_ancestor_row(self):
        frame = image(MENU/"tree/previews/macos/after/light/gpui/skip.png")
        self.assertEqual(NATIVE["highlights"](frame, 1, 215),
                         [[98, 158, 147, 24], [250, 217, 96, 24]])

    def test_reduced_archive_cannot_be_used_for_standard_glass(self):
        with self.assertRaises(AssertionError):
            NATIVE["compare"](MENU/"tree/previews/macos/after", "dark")

    def test_recorded_appkit_and_quartz_prefixes_are_distinct(self):
        folder = MENU/"tree/previews/macos/typing/swiftui"
        events = json.loads((folder/"events.json").read_text())["events"]
        self.assertTrue(all(event["actions"] == event["selection"] == 0 for event in events))
        self.assertEqual(len(events), 14)
        for source in ("appkit", "quartz"):
            for query, top in {"s": 158, "o": 241, "d": 110, "r": 241, "ss": 158,
                               "so": 206 if source == "quartz" else 241}.items():
                frame = image(folder/f"{source}-{query}.png")
                self.assertEqual(NATIVE["highlights"](frame, 1), [[98, top, 147, 24]])

    def test_keypress_retry_cannot_discard_a_changed_frame(self):
        # The archive check already replays both Quartz runs. Simulate the
        # hosted Mac returning the open panel again after the first Down.
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            copytree(MENU/"tree/previews/macos/quartz/light", folder/"light")
            app = folder/"light/gpui"
            receipt = json.loads((app/"events.json").read_text())
            receipt["frameRetries"] = {"first": 1}
            (app/"events.json").write_text(json.dumps(receipt))
            retry = app/"first-unchanged-1.png"
            retry.write_bytes((app/"opened.png").read_bytes())
            settled = NATIVE["compare"](folder, "light", reduced=True)
            self.assertEqual(settled["matching_stops"], 14)

            # A wrong row must be graded, even if a later capture was correct.
            retry.write_bytes((app/"style.png").read_bytes())
            with self.assertRaises(AssertionError):
                NATIVE["load"](app, "light", reduced=True)
            retry.write_bytes((app/"opened.png").read_bytes())
            (app/"first.png").write_bytes(retry.read_bytes())
            with self.assertRaisesRegex(AssertionError, "unchanged"):
                NATIVE["load"](app, "light", reduced=True)

    def test_escape_preserves_the_single_selected_command(self):
        for stage in ("chosen", "reopen", "prefix", "cancel"):
            self.assertTrue(NATIVE["check_event"](dict(name=stage, actions=1, selection=7)))
            self.assertFalse(NATIVE["check_event"](dict(name=stage, actions=2, selection=7)))
            self.assertFalse(NATIVE["check_event"](dict(name=stage, actions=1, selection=6)))
        self.assertFalse(NATIVE["check_event"](dict(name="skip", actions=1, selection=7)))
