"""A visually correct table can still be unusable through AppKit."""
import json
from pathlib import Path
import runpy
from shutil import copyfile, copytree
from tempfile import TemporaryDirectory
import unittest

study = runpy.run_path(str(Path(__file__).with_name("verify-outlines.py")))


class OutlineTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.table = copytree(study["ROOT"] / "table/light/gpui", Path(tmp.name) / "gpui")
        self.path = self.table / "outline.jsonl"
        self.frames = {r["step"]: r for r in map(json.loads, self.path.read_text().splitlines())}
        # Project the frozen capture into the current focus contract in
        # this temporary fixture only. Selection and pixels stay unchanged.
        collapsed = self.frames["close-click"]
        collapsed["focused"] = False
        next(row for row in collapsed["rows"] if row["name"] == "Albums")["focused"] = True

    def reject(self, reason):
        self.path.write_text("".join(json.dumps(r) + "\n" for r in self.frames.values()))
        with self.assertRaisesRegex(AssertionError, reason):
            study["table"](self.table, study["TABLE"]["ROOT"] / "mac/light/swiftui", False)

    def test_sorted_row_must_keep_the_same_appkit_object(self):
        cascade = next(r for r in self.frames["numeric"]["rows"] if r["name"] == "Cascade")
        cascade["token"] = -1
        self.reject("replaced during reorder")

    def test_collapse_must_focus_the_visible_parent(self):
        collapsed = self.frames["close-click"]
        collapsed["focused"] = True
        collapsed["rows"][0]["focused"] = False
        self.reject("close-click.*focus")

    def test_collapse_must_not_select_the_focused_parent(self):
        self.frames["close-click"]["selected"] = ["Albums"]
        self.reject("close-click.*logical selection")

    def test_a_hidden_column_must_leave_the_cell_tree_too(self):
        self.frames["hidden"]["rows"][0]["cells"].insert(1, "Folder")
        self.reject("cell contents")

    def test_menu_dismissal_must_restore_focus_even_when_selection_is_unchanged(self):
        self.frames["command-dismiss"]["rows"][-1]["focused"] = False
        self.reject("command-dismiss.*focus")

    def test_open_menu_must_expose_its_commands_before_activation(self):
        self.frames["first"]["menu"] = []
        self.reject("first.*menu")

    def test_a_row_must_not_extend_into_the_header_after_scrolling(self):
        self.frames["last"]["rows"][0]["y"] -= 10
        self.reject("last.*clip")

    def test_a_late_correct_frame_cannot_conceal_the_first_stale_drop(self):
        # Reuse the actual stale frame from the light Mac branch move.
        # A later correct image must not conceal the earlier drop indicator.
        conditions = json.loads((self.table / "conditions.json").read_text())
        for step in ("edge-drop", "edge-return", "drag", "nested", "branch"):
            conditions[step + "-idle.png"] = conditions[step + ".png"]
            copyfile(self.table / (step + ".png"), self.table / (step + "-idle.png"))
        copyfile(study["ROOT"] / "before/branch/branch.png", self.table / "branch.png")
        with self.assertRaisesRegex(AssertionError, "branch.*row pixels changed after drop"):
            study["TABLE"]["check_drop_frames"](self.table, conditions)

    def test_dragging_outside_the_viewport_preserves_logical_selection(self):
        # The highlight has left the viewport, but AXSelectedRows must
        # still contain Cascade until the user releases or cancels.
        self.frames["edge-bottom"]["selected"] = []
        self.reject("edge-bottom.*logical selection")


class NavigationTests(unittest.TestCase):
    navigation = runpy.run_path(str(Path(__file__).with_name("verify-outline-navigation.py")))

    def test_collapsed_child_and_offscreen_row_have_different_focus(self):
        folder = self.navigation["ROOT"] / "table/light/gpui"
        frames = {f["step"]: f for f in map(json.loads, (folder / "outline.jsonl").read_text().splitlines())}
        verify = self.navigation["verify_frame"]
        closed = frames["closed"]
        closed["focused"] = False
        closed["rows"][0]["focused"] = True
        verify(folder, True, closed, 14, 24, False, {})
        closed["rows"][0]["focused"] = False
        closed["rows"][1]["focused"] = True
        with self.assertRaisesRegex(AssertionError, "closed.*focus"):
            verify(folder, True, closed, 14, 24, False, {})
        top = frames["top"]
        verify(folder, True, top, 12, 0, False, {})
        top["focused"] = False
        top["rows"][0]["focused"] = True
        with self.assertRaisesRegex(AssertionError, "top.*focus"):
            verify(folder, True, top, 12, 0, False, {})

    def test_stale_first_sidebar_frame_fails_even_when_ax_updated(self):
        folder = self.navigation["ROOT"] / "sidebar/light/gpui"
        _, local, *_ = map(json.loads, (folder / "outline.jsonl").read_text().splitlines())
        with TemporaryDirectory() as tmp:
            copyfile(folder / "initial.png", Path(tmp) / "local.png")
            with self.assertRaisesRegex(AssertionError, "local.*painted selection"):
                self.navigation["verify_frame"](Path(tmp), False, local, 3, 0, False, {})

    def test_metal_peer_requires_parent_focus_without_selection(self):
        study = runpy.run_path(str(Path(__file__).with_name("verify-desktop-table.py")))
        frames = study["load"](study["ARCHIVE"] / "light/core.json")["states"]
        collapsed = next(frame for frame in frames if frame["step"] == "close-click")
        with self.assertRaisesRegex(AssertionError, "close-click.*Albums"):
            study["check_peer"](collapsed)
        collapsed["ax"]["rows"][0][3] = True
        study["check_peer"](collapsed)

    def test_revealing_a_retained_offscreen_row_preserves_its_object(self):
        folder = self.navigation["ROOT"] / "table/light/gpui"
        first, bottom, *_ = map(json.loads, (folder / "outline.jsonl").read_text().splitlines())
        previous = {i + 1: row["token"] for i, row in enumerate(first["order"])}
        # A newly allocated element would still match the pixels and label.
        bottom["order"][-1]["token"] = bottom["rows"][-1]["token"] = -1
        with self.assertRaisesRegex(AssertionError, "Wind.*lost identity"):
            self.navigation["verify_frame"](folder, True, bottom, 0, 91, False, previous)


class ExternalClientTests(unittest.TestCase):
    client = runpy.run_path(str(Path(__file__).with_name("verify-outline-client.py")))

    def test_a_returned_row_must_survive_the_next_call(self):
        for control in ("sidebar", "table"):
            with self.subTest(control=control), self.assertRaisesRegex(AssertionError, "outside.*expired reference"):
                self.client["grade"](self.client["ROOT"] / "before", control)

    def test_a_scroll_that_moves_the_pixels_can_still_report_failure_to_the_client(self):
        for control in ("sidebar", "table"):
            with self.subTest(control=control), self.assertRaisesRegex(AssertionError, "scroll.*AX error"):
                self.client["grade"](self.client["ROOT"] / "scroll-error", control)
