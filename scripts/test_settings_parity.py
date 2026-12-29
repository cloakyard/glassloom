"""Reject lost keyboard ownership, leaked selection and stale settings edits."""
from contextlib import contextmanager
from copy import deepcopy
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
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


class PreferencesAccessTests(unittest.TestCase):
    @contextmanager
    def reject_change(self, host, step, study="focus"):
        """Change one external observation and replay the real desktop grader."""
        check = runpy.run_path(str(Path(__file__).with_name(f"verify-preferences-{study}.py")))
        folder = check["ARCHIVE"] / host
        if host == "linux":
            folder /= "wayland/2"
        data = read(folder / "observations.json")
        rows = data["states"] if host == "windows" else data
        row, = [frame for frame in rows if frame["state"] == step]
        yield row.get("automation", row)
        with TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out / "observations.json").write_text(json.dumps(data))
            if host == "mac":
                (out / "keyboard-navigation.txt").write_text("on")
            with self.assertRaises(AssertionError, msg=(host, study, step)):
                check["replay"](out, host)

    def test_reversed_reading_order_fails_even_with_correct_tab_focus(self):
        for host in ("mac", "windows", "linux"):
            with self.subTest(host=host), self.reject_change(host, "lock-sound", "availability") as row:
                row["controls"].reverse()

    def test_partial_stepper_remains_accessible_after_reverse_tab(self):
        for host in ("mac", "windows"):
            with self.subTest(host=host), self.reject_change(host, "return") as row:
                row["controls"].pop()

    def test_events_describe_the_current_target(self):
        for host in ("mac", "linux"):
            with self.subTest(host=host), self.reject_change(host, "next") as row:
                row["events"][0]["role"] = "slider"
        with self.reject_change("mac", "louder") as row:
            row["events"][0]["value"] = 0.5

    def test_open_focus_is_on_the_window(self):
        for host in ("mac", "windows"):
            with self.subTest(host=host), self.reject_change(host, "open") as row:
                row["focused"]["role"] = "Button"
        with self.reject_change("linux", "open") as row:
            row["events"] = [dict(name="Bell", role="radio button", event="object:state-changed:focused", detail=1)]

    def test_uia_range_limits_and_increments_match_the_keyboard(self):
        for key in ("min", "max", "step", "page"):
            with self.subTest(key=key), self.reject_change("windows", "section-lock", "availability") as row:
                row["controls"][1]["range"][key] = 10
        with self.reject_change("windows", "repeat") as row:
            row["controls"][-1]["range"]["step"] = 1

    def test_uia_visible_siblings_stay_inside_the_pane_and_group(self):
        with self.subTest("pane"), self.reject_change("windows", "return") as row:
            row["controls"][1]["rect"][3] += 1
        with self.subTest("group"), self.reject_change("windows", "mirror") as row:
            row["controls"][2]["rect"][0] += 10


if __name__ == "__main__":
    unittest.main()
