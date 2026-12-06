"""Guard the desktop restoration record and the idle-window comparison."""
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "evidence/macos/preferences"
spec = importlib.util.spec_from_file_location("preferences", HERE / "verify-preferences.py")
preferences = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preferences)


class Preferences(unittest.TestCase):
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
