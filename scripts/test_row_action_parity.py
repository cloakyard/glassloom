"""Ensure every checkpoint matters to the row-action comparison."""
from pathlib import Path
import runpy
import unittest

grader = runpy.run_path(str(Path(__file__).with_name("verify-row-action-parity.py")))


class RowActionChecks(unittest.TestCase):
    def test_sheet_must_own_focus_and_return_to_its_row(self):
        root = grader["PROOF"] / "mac/light"
        native = grader["read"](root / "swiftui/observations.json")["states"]
        reference = {r["state"]: r for r in native}
        for state, key, value in [("alert", "focusedRole", "AXWindow"),
                                  ("confirmation", "focusedNames", ["Review Larch?"]),
                                  ("other-cancel", "focusedNames", ["Lagoon"])]:
            with self.subTest(state=state):
                trial = grader["read"](root / "gpui/observations.json")["states"]
                next(row for row in trial if row["state"] == state)[key] = value
                with self.assertRaises(AssertionError):
                    grader["check_sheet_focus"](trial, reference)

    def test_commands_keep_their_menu_parent_and_single_highlight(self):
        folder = grader["PROOF"] / "mac/light/gpui"
        faults = [
            ("open", "focusedRole", "AXWindow"), ("first", "sha256", "bad"),
            ("request-second", "focusedNames", ["Mark for review…"]),
            ("stale-press", "result", 0), ("stale-reopen", "result", 0),
            ("cancel", "focusedNames", ["Lagoon"]),
        ]
        for phase, key, value in faults:
            with self.subTest(phase=phase):
                trial = grader["read"](folder / "observations.json")
                next(step for step in trial["menuTraversal"] if step["phase"] == phase)[key] = value
                with self.assertRaises(AssertionError):
                    grader["check_menu_focus"](folder, trial)
        for key, value in [("selected", True), ("focused", True), ("parent", "AXWindow")]:
            with self.subTest(key=key):
                trial = grader["read"](folder / "observations.json")
                first = next(step for step in trial["menuTraversal"] if step["phase"] == "first")
                first["items"][1][key] = value
                with self.assertRaises(AssertionError):
                    grader["check_menu_focus"](folder, trial)

    def test_reveal_must_keep_focus_in_the_nested_menu(self):
        for theme in ("light", "dark"):
            file = grader["PROOF"] / "mac" / theme / "early-focus.txt"
            with self.assertRaises(AssertionError):
                grader["check_menu_tree"](file.read_text().splitlines())

    def test_command_color_follows_the_active_row(self):
        folder = grader["PROOF"] / "mac/dark/gpui"
        trial = grader["read"](folder / "observations.json")
        first = next(step for step in trial["menuTraversal"] if step["phase"] == "first")
        menu = next(row for row in trial["states"] if row["state"] == "menu")
        with self.assertRaises(AssertionError):
            grader["command_colors"](folder, first, menu, 1)

    def setUp(self):
        self.rows = grader["read"](grader["PROOF"] / "web.json")["chromium"]["light"]

    def test_click_target_stays_independent_of_selection(self):
        frame = self.rows["views"]["other-alert"]
        reference = grader["reference"]("light")["other-alert"]
        grader["check_view"](frame, reference, "other-alert")
        for fault in (dict(target="Review Larch?"), dict(selection="Lagoon"), dict(focus="listbox"),
                      dict(receipts=[1, 0]), dict(places=3)):
            with self.subTest(fault=fault), self.assertRaises(AssertionError):
                grader["check_view"]({**frame, **fault}, reference, "other-alert")

    def test_stale_accept_after_close(self):
        self.rows["closed"]["receipts"] = [0, 1]
        with self.assertRaises(AssertionError):
            grader["check_interruption"](self.rows, False)

    def test_replaced_alert_and_held_enter(self):
        for phase in ("late", "held"):
            with self.subTest(phase=phase):
                frame = self.rows["interrupt"][phase]
                frame["receipts"][0] = 1
                with self.assertRaises(AssertionError):
                    grader["check_interruption"](self.rows, False)
                frame["receipts"][0] = 0

    def test_tablet_click_uses_current_input_only(self):
        for event, direct in self.rows["opener"].items():
            with self.subTest(event=event):
                self.rows["opener"][event] = not direct
                with self.assertRaises(AssertionError):
                    grader["check_interruption"](self.rows, False)
                self.rows["opener"][event] = direct

    def test_direct_slide_loses_active_row(self):
        self.rows["slide"]["lift"]["target"] = "Remove Lake?"
        with self.assertRaises(AssertionError):
            grader["check_interruption"](self.rows, False)

    def test_reduced_motion_requires_both_controls_to_stop(self):
        with self.assertRaises(AssertionError):
            grader["check_interruption"](self.rows, True)
        self.rows["slide"]["reveal"]["duration"] = 0
        with self.assertRaises(AssertionError):
            grader["check_interruption"](self.rows, True)
        self.rows["interrupt"]["entrance"] = []
        grader["check_interruption"](self.rows, True)


if __name__ == "__main__":
    unittest.main()
