"""Reject stale renderings and re-created accessibility peers despite valid host state."""
import json
from pathlib import Path
import runpy
from shutil import copyfile, copytree
from tempfile import TemporaryDirectory
import unittest

table = runpy.run_path(str(Path(__file__).with_name("verify-table.py")))


class TableReplayTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = copytree(table["ROOT"] / "x11/1.25", Path(temp.name) / "x11")

    def verify(self):
        table["verify"](self.folder, table["ROOT"] / "mac/light/swiftui", "x11", scale=1.25)

    def test_sort_must_move_the_painted_cells(self):
        copyfile(self.folder / "next.png", self.folder / "numeric.png")
        with self.assertRaisesRegex(AssertionError, "marker"):
            self.verify()

    def test_reordering_cannot_reuse_an_accessible_row_for_a_different_item(self):
        path = self.folder / "states.json"
        data = json.loads(path.read_text())
        sorted_frame = next(row for row in data if row["state"] == "numeric")
        sorted_frame["retained"][0] = "Glass"
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(AssertionError, "numeric"):
            self.verify()

    def test_collapse_cannot_leave_a_highlight_on_a_different_row(self):
        copyfile(self.folder / "reset.png", self.folder / "close-click.png")
        with self.assertRaisesRegex(AssertionError, "highlight"):
            self.verify()

    def test_hiding_a_column_must_change_the_painted_dividers(self):
        copyfile(self.folder / "selected.png", self.folder / "hidden.png")
        with self.assertRaisesRegex(AssertionError, "hidden"):
            self.verify()

    def test_menu_navigation_must_paint_the_command_that_enter_will_invoke(self):
        copyfile(self.folder / "move-first.png", self.folder / "move-command.png")
        with self.assertRaisesRegex(AssertionError, "menu highlight"):
            self.verify()

    def test_rejected_moves_must_not_reach_the_host_even_if_the_order_is_unchanged(self):
        with (self.folder / "app.log").open("a") as log:
            log.write("move 14 Some(1) Some(2)\n")
        with self.assertRaisesRegex(AssertionError, "move callbacks"):
            self.verify()

    def test_hold_cannot_commit_before_the_mouse_button_is_released(self):
        path = self.folder / "edits.json"
        data = json.loads(path.read_text())
        next(row for row in data if row["state"] == "edge-bottom")["moves"] += 1
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(AssertionError, "move dispatch"):
            self.verify()

    def test_move_past_the_last_sibling_is_unavailable_to_assistive_technology(self):
        path = self.folder / "edits.json"
        data = json.loads(path.read_text())
        next(row for row in data if row["state"] == "command-bottom")["enabled"][-1] = True
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(AssertionError, "available commands"):
            self.verify()

    def test_a_broken_insertion_line_cannot_pass_with_correct_row_positions(self):
        from unittest.mock import patch

        def broken(folder, name):
            image = table["read_rgb"](folder, name)
            if name == "edge-pending":
                image[:, 250:260] = 255
            return image

        with patch.dict(table["pixels"].__globals__, read_rgb=broken):
            with self.assertRaisesRegex(AssertionError, "insertion line"):
                self.verify()


class RetinaTableTests(unittest.TestCase):
    def test_restoring_a_column_places_both_dividers_on_the_backing_grid(self):
        root = table["REPO"] / "evidence/performance/table-order/retina"
        for theme in ("light", "dark"):
            with self.subTest(theme=theme):
                folder = root / theme
                layout = json.loads((folder / "swiftui/shown.json").read_text())
                self.assertEqual(layout["columns"], [258.5, 419.5, 533])
                self.assertEqual(layout["scale"], 2)
                state = json.loads((folder / "gpui/shown.json").read_text())
                self.assertEqual(state["widths"], [248.5, 161, 113.5])
                self.assertEqual(state["selection"], layout["selection"])
                args = ("shown", layout, 2, theme == "dark", [layout["selection"]])
                swift, _ = table["pixels"](folder / "swiftui", *args)
                rows, _ = table["pixels"](folder / "gpui", *args)
                self.assertEqual(rows, swift)
                # The previous model rounded away half a point after the same edit.
                before = folder / "before/gpui"
                old = json.loads((before / "shown.json").read_text())
                self.assertEqual(old["widths"], [248, 161, 114])
                with self.assertRaisesRegex(AssertionError, "258.5"):
                    table["pixels"](before, *args)
