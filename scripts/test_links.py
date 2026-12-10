"""Reject dropped activation, stale destinations and incorrect focus at each step."""
import copy
import json
from pathlib import Path
import runpy
import shutil
import tempfile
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

    def test_windows_before_destination_support(self):
        for theme in ("light", "dark"):
            folder = ROOT/"windows/before"/theme
            events = json.loads((folder/"links.json").read_text())
            rows = json.loads((folder/"observations.json").read_text())["states"]
            for event, row in zip(events, rows, strict=True):
                self.assertEqual(event["name"], row["state"])
                link = row["automation"]["controls"][0]
                self.assertEqual(link["role"], "Hyperlink")
                self.assertNotIn("value", link)
                self.assertEqual(event["description"], "")
                if event["name"] in ("first-ax", "disabled-ax"):
                    focus = row["automation"]["focused"]["role"] == "Hyperlink"
                    frame = verify["read"](folder, event["name"], 1)
                    tile = verify["row"](frame, 1, 0)
                    box = verify["bounds"](abs(tile - tile[0, 0]).max(2) > 22, 1)
                    self.assertEqual(box[3] - box[2] >= 18, focus)
                    self.assertEqual(focus, event["name"] == "first-ax")

    def test_windows_rejects_stale_url_and_disabled_open(self):
        grade = runpy.run_path(str(Path(__file__).with_name("verify-windows-links.py")))["grade"]
        source = ROOT/"windows/light"
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            for path in [*source.glob("*.png"), source/"observations.json", source/"app.log"]:
                shutil.copyfile(path, folder/path.name)
            events = json.loads((source/"links.json").read_text())
            for state, key, value in (("changed", "destination", verify["FIRST"]),
                                      ("disabled-ax", "opens", [verify["FIRST"]]*4)):
                with self.subTest(state=state):
                    changed = copy.deepcopy(events)
                    next(e for e in changed if e["name"] == state)[key] = value
                    (folder/"links.json").write_text(json.dumps(changed))
                    with self.assertRaises(AssertionError):
                        grade(folder, "light")
