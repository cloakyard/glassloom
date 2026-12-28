"""Reject lost keyboard ownership, leaked selection and stale settings edits."""
from copy import deepcopy
from pathlib import Path
import runpy
import unittest

grade = runpy.run_path(str(Path(__file__).with_name("verify-settings-parity.py")))
read = grade["read"]
proof = grade["PROOF"]


class SettingsParityTests(unittest.TestCase):
    def setUp(self):
        self.reference = read(grade["RETURN"] / "results.json")["light"]["swiftui"]["states"]
        self.check = grade["settings"]
        self.current = read(proof / "web.json")["chromium"]["light"]
        self.previous = read(proof / "before.json")["chromium"]["light"]

    def test_held_return_cannot_reopen_or_dismiss(self):
        for edge in ("open", "close"):
            with self.subTest(edge=edge), self.assertRaises(AssertionError):
                self.check({**self.current, edge: self.previous[edge]})

    def test_tab_loop_cannot_escape(self):
        for path in ("reverse", "forward", "conditional"):
            with self.subTest(path=path), self.assertRaises(AssertionError):
                self.check({**self.current, path: self.previous[path]})

    def test_cancelled_composition_must_allow_new_edits(self):
        for key in ("restored", "edited"):
            with self.subTest(key=key), self.assertRaises(AssertionError):
                self.check({**self.current, key: self.previous[key]})

    def test_parent_must_not_take_nested_or_ime_keys(self):
        for key in self.current["delegated"]:
            change = deepcopy(self.current)
            change["delegated"][key] = False
            with self.subTest(key=key), self.assertRaises(AssertionError):
                self.check(change)

    def test_web_return_requires_same_window_filter_selection_and_edit(self):
        current = read(proof / "windows.json")["firefox"]["dark"]["states"]
        for state, key, value in (("first-return", "selected", "Lake"), ("second-typed", "query", "laz"),
                                  ("second-return", "target", "Find places"), ("first-typed", "summary", grade["HOME"]),
                                  ("second-refocused", "window", "first"), ("settings", "open", False)):
            changed = deepcopy(current)
            changed[state][key] = value
            with self.subTest(key=key), self.assertRaises(AssertionError):
                grade["web_returns"](self.reference, changed)

    def test_matching_result_count_does_not_prove_desktop_focus(self):
        current = read(grade["RETURN"] / "windows/light/results.json")["states"]
        current["second-return"]["focused_role"] = "Edit"
        with self.assertRaises(AssertionError):
            grade["compare_returns"](self.reference, current, "Edit", "Window")

    def test_old_mac_window_focus_does_not_substitute_for_editor(self):
        pair = read(grade["EVIDENCE"] / "macos/inspection/library/visible.json")["settings-return"]["light"]
        pair["gpui"]["frames"][5]["focusedRole"] = "AXWindow"
        with self.assertRaises(AssertionError):
            grade["mac_focus"](pair, self.reference)

    def test_windows_tab_cannot_skip_switch(self):
        focus = read(grade["ARM"] / "settings-access/results.json")["windows_focus"]
        focus["tab-1"] = focus["tab-3"]
        with self.assertRaises(AssertionError):
            grade["check_tab_order"](focus)


if __name__ == "__main__":
    unittest.main()
