"""Reject lost keyboard ownership, leaked selection and stale settings edits."""
from contextlib import contextmanager
from copy import deepcopy
import json
from pathlib import Path
import runpy
import shutil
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


class LibrarySettingsAccessTests(unittest.TestCase):
    @contextmanager
    def reject_change(self, study="access", platform="windows"):
        check = runpy.run_path(str(Path(__file__).with_name(f"verify-library-settings-{study}.py")))
        source = {
            ("access", "windows"): grade["ARM"] / "settings-access",
            ("access", "swiftui"): check["ARCHIVE"] / "light/swiftui",
            ("return", "windows"): grade["RETURN"] / "windows/light",
            ("return", "linux"): grade["RETURN"] / "linux/light/wayland-1",
        }[study, platform]
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            data = read(source / "observations.json")
            frames = read(source / "readback.json")
            rows = {r["state"]: r for r in data["states"]}
            swaps = {}
            yield rows, swaps
            # Substitute a real frame along with its matching OCR and digest.
            # The test must fail on the focus mismatch, not the file hash.
            for state in rows:
                original = swaps.get(state, state)
                shutil.copyfile(source / (original+".png"), folder / (state+".png"))
                frames[state] = frames[original]
            (folder / "observations.json").write_text(json.dumps(data))
            (folder / "readback.json").write_text(json.dumps(frames))
            with self.assertRaises(AssertionError):
                if study == "access":
                    check["grade"](folder, windows=platform == "windows")
                else:
                    check["grade"](folder, platform=platform)

    def test_native_profile_focus_reads_the_new_value(self):
        with self.reject_change(platform="swiftui") as (rows, _):
            rows["previews"]["focusedNames"] = ["Home"]

    def test_painted_ring_must_follow_each_tab(self):
        for index in range(1, 5):
            with self.subTest(index=index), self.reject_change() as (_, swaps):
                swaps[f"tab-{index}"] = "tab-start" if index == 1 else f"tab-{index-1}"

    def test_picker_focus_moves_before_selection(self):
        with self.subTest("ring"), self.reject_change() as (_, swaps):
            swaps["picker-left"] = "large"
        with self.subTest("selection"), self.reject_change() as (rows, _):
            rows["picker-left"]["automation"]["focused"]["selected"] = True

    def test_painted_thumb_moves_after_arrow_key(self):
        check = runpy.run_path(str(Path(__file__).with_name("verify-library-settings-access.py")))
        folder = grade["ARM"] / "settings-access"
        row, = [r for r in read(folder / "observations.json")["states"] if r["state"] == "slider-right"]
        row["state"] = "strength"  # Same slider focus, previous thumb position.
        with self.assertRaises(AssertionError):
            check["check_windows_focus"](folder, row, ("Slider", "Glass strength"))

    def test_stale_value_on_the_focused_slider(self):
        with self.reject_change() as (rows, _):
            rows["slider-right"]["automation"]["focused"]["range"]["value"] = .75

    def test_bare_key_cannot_edit_the_inactive_search(self):
        with self.subTest("value"), self.reject_change("return") as (rows, _):
            field, = [p for p in rows["second-typed"]["automation"]["controls"] if p["role"] == "Edit"]
            field["value"] = "laz"
        with self.subTest("ring"), self.reject_change("return") as (_, swaps):
            swaps["second-typed"] = "second-filtered"

    def test_window_cannot_inherit_the_other_library_selection(self):
        with self.subTest("UIA selection"), self.reject_change("return") as (rows, _):
            pine, = [p for p in rows["first-return"]["automation"]["controls"] if p["role"] == "TreeItem"]
            pine["selected"] = True
        with self.subTest("AT-SPI label"), self.reject_change("return", "linux") as (rows, _):
            labels = rows["first-return"]["labels"]
            labels[labels.index("Selected: No selection")] = "Selected: Lake"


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
