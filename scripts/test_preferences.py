"""Guard the desktop restoration record and the idle-window comparison."""
from contextlib import redirect_stdout
from importlib.machinery import SourceFileLoader
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "evidence/macos/preferences"
spec = importlib.util.spec_from_file_location("preferences", HERE / "verify-preferences.py")
preferences = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preferences)


class Preferences(unittest.TestCase):
    def test_failed_probe_restores_both_preferences(self):
        loader = SourceFileLoader("capture", str(HERE / "compare-preferences"))
        capture = importlib.util.module_from_spec(importlib.util.spec_from_loader("capture", loader))
        loader.exec_module(capture)
        state = {"tint": "0.375", "transparency": "off", "contrast": "standard",
                 "settings-running": "no", "close-settings": ""}

        def settings(cmd, **_):
            _, key, *value = cmd
            if value:
                state[key] = value[0]
            if key == "close-settings":
                self.assertEqual((state["tint"], state["transparency"]), ("0.375", "off"))
                state["closed"] = True
            return state[key]

        def launch(cmd, **kwargs):
            process = MagicMock()
            process.__enter__.return_value = process
            if kwargs["env"]["GLASSLOOM_PREFERENCE_STUDY"] == "reduced":
                self.assertEqual((state["tint"], state["transparency"]), ("0", "on"))
                process.wait.return_value = 1
            else:
                process.wait.return_value = 0
            return process

        with (tempfile.TemporaryDirectory() as tmp, patch.object(capture, "pane"),
              patch.object(capture.signal, "signal"), patch.object(capture.time, "sleep"),
              patch.object(capture.subprocess, "check_output", settings),
              patch.object(capture.subprocess, "Popen", launch), redirect_stdout(io.StringIO())):
            with self.assertRaisesRegex(RuntimeError, "reduced failed"):
                capture.live("probe", Path(tmp), "control")
            preferences.check_settings(json.loads((Path(tmp) / "settings.json").read_text()))
            self.assertTrue(state["closed"])

    def test_unrestored_desktop(self):
        for key, value in [("tint", .25), ("reduce_transparency", True)]:
            log = json.loads((DATA / "settings.json").read_text())
            log["after"][key] = value
            with self.assertRaisesRegex(ValueError, "not restored"):
                preferences.check_settings(log)

    def test_mid_capture_change(self):
        log = json.loads((DATA / "settings.json").read_text())
        log["samples"][2]["after"] = .75
        with self.assertRaisesRegex(ValueError, "50%"):
            preferences.check_settings(log)

    def test_missing_endpoint(self):
        log = json.loads((DATA / "settings.json").read_text())
        log["samples"].pop()
        with self.assertRaises(ValueError):
            preferences.check_settings(log)

    def test_stale_idle_frame(self):
        read = preferences.read_rgb

        def stale(directory, name):
            return read(directory, "reduced" if name == "restored" else name)

        with patch.object(preferences, "read_rgb", stale), self.assertRaisesRegex(ValueError, "recover"):
            preferences.grade(DATA)

    def test_backdrop_leak(self):
        read = preferences.read_rgb

        def leak(directory, name):
            if directory.parent.name == "reduced" and name == "chart-gpui-050":
                return read(DATA / "grid/light", name)
            return read(directory, name)

        with patch.object(preferences, "read_rgb", leak), self.assertRaisesRegex(ValueError, "leaked"):
            preferences.grade(DATA)


paired_spec = importlib.util.spec_from_file_location("paired", HERE / "verify-paired-opaque.py")
paired = importlib.util.module_from_spec(paired_spec)
paired_spec.loader.exec_module(paired)


class PairedOpacity(unittest.TestCase):
    def setUp(self):
        self.frame = paired.read_rgb(DATA/"paired/light", "chart-opaque-000")
        _, masks = paired.capsule_masks(self.frame, 365)
        self.inside = masks["interior"]
        self.label = paired.np.s_[341:389, 594:806]

    def measure(self):
        return paired.measure(self.frame, self.inside, self.label, "Clear")

    def test_white_ink_on_clear(self):
        self.assertEqual(self.measure()["ink"], 255)

    def test_missing_label(self):
        self.frame[self.label] = 79
        with self.assertRaisesRegex(ValueError, "missing"):
            self.measure()

    def test_wrong_foreground(self):
        text = self.frame[self.label]
        text[text == 255] = 0
        with self.assertRaisesRegex(ValueError, "contrast"):
            self.measure()

    def test_one_leaking_channel(self):
        self.frame[365, 540, 0] += 1
        with self.assertRaisesRegex(ValueError, "leak"):
            self.measure()

    def test_unrestored_clear(self):
        read = paired.read_rgb

        def stale(directory, name):
            return read(directory, "chart-opaque-000" if name == "chart-restored-000" else name)

        with patch.object(paired, "read_rgb", stale), self.assertRaisesRegex(ValueError, "restored"):
            paired.grade(DATA/"paired")
