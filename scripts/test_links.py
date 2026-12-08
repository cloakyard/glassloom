"""Reject dropped activation, stale destinations and incorrect focus at each step."""
import copy
import json
from pathlib import Path
import runpy
import unittest

verify = runpy.run_path(str(Path(__file__).with_name("verify-links.py")))
ROOT = verify["ROOT"]


class Links(unittest.TestCase):
    def mutations(self, path, linux, nav, cases):
        phases = json.loads((ROOT / path).read_text())["phases"]
        verify["check_events"](phases, linux, nav)
        for name, key, value in cases:
            with self.subTest(name=name, key=key), self.assertRaises(AssertionError):
                changed = copy.deepcopy(phases)
                next(p for p in changed if p["name"] == name)[key] = value
                verify["check_events"](changed, linux, nav)

    def test_mac_focus_and_action_routing(self):
        self.mutations("navigation/light/gpui/links.json", False, True, [
            ("disabled", "focus", 0), ("return", "actions", 4), ("space", "actions", 2),
            ("disabled-ax", "actions", 4), ("changed-ax", "actions", 4)])
        self.mutations("dark/swiftui/links.json", False, False, [
            ("focus", "focus", 0), ("space", "actions", 3), ("beyond", "actions", 2)])

    def test_linux_accessibility_and_destination(self):
        self.mutations("linux/dark/wayland-2/focus.json", True, True, [
            ("changed", "destination", verify["FIRST"]), ("disabled", "verbs", ["click"]),
            ("labels", "actions", 2), ("rest", "roles", [["Field notes", "push button"]])])
