"""Regrade speech, audio and AT-SPI focus independently on the recorded desktops."""
from datetime import datetime
import json
from pathlib import Path
import runpy
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/interaction/library-speech/named"
speech = runpy.run_path(str(ROOT / "ports/linux/library_speech.py"))
failures = speech["failures"]
study = runpy.run_path(str(ROOT / "scripts/verify-library-keymap.py"))


def recorded(run):
    return json.loads((ARCHIVE / run / "results.json").read_text())


class LibrarySpeechTests(unittest.TestCase):
    def test_recorded_reader_displays(self):
        for name, display, missed in (
            ("x11", "x11", set()),
            ("wayland", "xwayland", {"filter", "settings"}),
            ("isolated-wayland", "isolated-xvfb", {"filter"}),
        ):
            for scale in (1, 2):
                with self.subTest(name=name, scale=scale):
                    report = recorded(f"{name}-{scale}")
                    self.assertEqual(report["scale"], scale)
                    self.assertEqual(report["backend"], "x11" if name == "x11" else "wayland")
                    self.assertEqual(report["reader_display"], display)
                    self.assertEqual(failures(report), report["failures"])
                    self.assertEqual(set(report["failures"]), missed)
                    if display == "xwayland":
                        self.assertEqual(report["interrupted"], dict(state="settings", orca_exit=-11, library_exit=None))
                        self.assertIn("focus unavailable", report["failures"]["settings"])
                    else:
                        self.assertIsNone(report["interrupted"])

    def test_tree_role_alone_is_not_a_name(self):
        report = recorded("x11-1")
        report["states"]["list"]["phrases"] = ["tab", "tree."]
        self.assertEqual(failures(report), {"list": ["missing Places tree"]})

    def test_one_missing_key_echo_does_not_hide_a_later_failure(self):
        report = recorded("isolated-wayland-2")
        report["states"]["settings"]["phrases"] = ["Place Library frame"]
        self.assertEqual(set(failures(report)), {"filter", "settings"})

    def test_speech_cannot_hide_silence_or_wrong_focus(self):
        report = recorded("x11-1")
        report["states"]["list"]["active_audio_ms"] = 49
        report["states"]["selected"]["focus"] = report["states"]["list"]["focus"]
        self.assertEqual(failures(report), {"list": ["insufficient audio"], "selected": ["wrong focus"]})

    def test_selected_query_is_not_an_echo(self):
        report = recorded("x11-1")
        report["states"]["filter"]["phrases"] = ["Find places entry p selected."]
        self.assertEqual(failures(report), {"filter": ["missing p"]})

    def test_speech_and_insertion_diagnostics_stay_in_their_recording_window(self):
        interval = datetime(2026, 1, 1, 23, 59, 59), datetime(2026, 1, 2, 0, 0, 1)
        lines = [
            "23:59:58.000 - SPEECH OUTPUT: 'p' {}",
            "23:59:59.200 - AXUtilitiesEvent: Reason for object:text-changed:insert for entry: TextEventReason.UNKNOWN",
            "00:00:00.123 - DEFAULT: Not speaking inserted string due to lack of cause",
            "00:00:00.700 - SPEECH OUTPUT: 'Places tree.' {}",
            "00:00:01.000 - SPEECH OUTPUT: 'Pine.' {}",
        ]
        self.assertEqual(speech["speech_in_window"](lines, *interval), ["Places tree."])
        self.assertEqual(speech["filter_diagnostics"](lines, *interval), {"reasons": ["UNKNOWN"], "skipped": True})

    def test_reader_symbols_are_independent(self):
        layout = "xkb_keycodes Insert xkb_symbols { [ KP_Insert, Control_L ] } xkb_geometry Caps_Lock"
        self.assertEqual(speech["modifier_symbols"](layout), ["KP_Insert", "Control_L"])

    def test_gtk_control_does_not_excuse_missing_library_steps(self):
        report = recorded("x11-1")
        del report["states"]["list"], report["states"]["selected"]
        self.assertEqual(set(failures(report)), {"list", "selected"})
        self.assertEqual([name for name, _, _ in speech["checkpoints"]("gtk")],
                         ["opened", "filter", "find", "settings"])

    def test_shared_display_keymap_replay(self):
        archive = study["ARCHIVE"]
        summary = study["verify"](archive)
        self.assertEqual(summary, json.loads((archive/"summary.json").read_text()))
        keys = ["Insert", "KP_Insert", "Caps_Lock", "Control_L"]
        self.assertEqual(len(summary["runs"]), 14)
        for key, expected in study["cases"]():
            with self.subTest(key=key):
                report = json.loads((archive/key/"results.json").read_text())
                wtype = expected["keyboard"] == "wtype"
                echo = expected["client"] == "gtk" or expected["backend"] == "x11"
                self.assertEqual(report["reader_keys"]["opened"], keys)
                for step in ("filter", "find"):
                    self.assertEqual(report["reader_keys"][step], [] if wtype else keys)
                self.assertEqual(report["insertion"]["reasons"], ["TYPING" if echo else "UNKNOWN"])
                missed = set() if echo else {"filter"}
                if wtype:
                    missed.add("settings")
                    self.assertEqual(report["interrupted"], dict(state="settings", orca_exit=-11, library_exit=None))
                else:
                    self.assertIsNone(report["interrupted"])
                self.assertEqual(report["states"]["settings"]["focus"]["name"], "Profile")
                self.assertEqual(set(report["failures"]), missed)

    def test_reader_exit_fails_even_with_matching_speech(self):
        report = recorded("x11-1")
        report["interrupted"] = dict(state="settings", orca_exit=-11, library_exit=None)
        self.assertEqual(failures(report), {"settings": ["interrupted"]})

    def test_offline_report_includes_every_clip_and_missed_step(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "speech.html"
            study["write_report"](study["ARCHIVE"], path)
            page = path.read_text()
        self.assertEqual(page.count('src="data:audio/flac;base64,'), 76)
        self.assertEqual(page.count('<strong class="Missed">'), 14)
        self.assertEqual(page.count('<section data-scale='), 12)
        self.assertIn("No speech requested.", page)
        self.assertNotIn("{{", page)
