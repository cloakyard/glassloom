"""Regrade speech, audio and AT-SPI focus independently on the recorded desktops."""
import json
from pathlib import Path
import runpy
import unittest


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/interaction/library-speech/named"
failures = runpy.run_path(str(ROOT / "ports/linux/library_speech.py"))["failures"]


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

    def test_reader_exit_fails_even_with_matching_speech(self):
        report = recorded("x11-1")
        report["interrupted"] = dict(state="settings", orca_exit=-11, library_exit=None)
        self.assertEqual(failures(report), {"settings": ["interrupted"]})
