"""The painted fields must agree with the trace, even while the window rests."""
import json
import runpy
import tempfile
import unittest
from pathlib import Path

study = runpy.run_path(str(Path(__file__).with_name("verify-fields.py")))
ROOT = study["REFERENCE"]/"light/gpui"


def read(name):
    return study["read"](ROOT/(name+".png"), 2, metal=True)


class FieldsTest(unittest.TestCase):
    def test_stale_selection_despite_correct_focus(self):
        for expected, stale in [("previous", "shorten"), ("pair", "collapse"),
                                ("select", "three"), ("submit", "erase"),
                                ("password", "shorten"), ("three", "more")]:
            with self.subTest(expected=expected), self.assertRaises(AssertionError):
                study["measure"](read(stale), 2, "light", expected)

    def test_wrong_mask_spacing(self):
        image = read("three")
        image[270:310, 154:200] = image[270:310, 146:192].copy()
        with self.assertRaises(AssertionError):
            study["measure"](image, 2, "light", "three")

    def test_export_and_extra_submission_are_rejected(self):
        text = (ROOT/"states.txt").read_text()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            for step, old, new in [("blocked-copy", "clip=full", "clip=unexpected"),
                                   ("blocked-cut", "masked=3", "masked=0"),
                                   ("submit", "submits=1", "submits=2")]:
                line = next(s for s in text.splitlines() if s.startswith(step+" "))
                (path/"states.txt").write_text(text.replace(line, line.replace(old, new)))
                with self.subTest(step=step), self.assertRaises(AssertionError):
                    study["check_trace"](path)

    def test_accessible_role_and_focus_are_independent(self):
        source = study["REFERENCE"]/"linux/light/x11-1/accessibility.json"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            for key, value in [("role", "entry"), ("focused", False), ("label_matches", False)]:
                tree = json.loads(source.read_text())
                tree["three"]["password"][key] = value
                (path/"accessibility.json").write_text(json.dumps(tree))
                with self.subTest(key=key), self.assertRaises(AssertionError):
                    study["check_accessibility"](path)

    def test_plain_ranges_and_password_privacy(self):
        source = study["REFERENCE"]/"linux/light/x11-1/accessibility.json"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            for step, field, key, value in [
                ("select-word", "name", "caret", 9),
                ("extend-word", "name", "selections", [[5, 9]]),
                ("three", "password", "text_interface", True),
                ("select", "password", "value", "unexpected"),
                ("ax-select", "name", "selections", []),
                ("ax-caret", "name", "caret", 4),
                ("jump-home", "name", "value", "lake"),
            ]:
                tree = json.loads(source.read_text())
                tree[step][field][key] = value
                (path/"accessibility.json").write_text(json.dumps(tree))
                with self.subTest(step=step), self.assertRaises(AssertionError):
                    study["check_accessibility"](path)

    def test_accessibility_requests_must_repaint(self):
        folder = study["REFERENCE"]/"linux/light/x11-1"
        frames = study["inspect"](folder, 1, "light")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            for step, stale in [("ax-select", "select-word"), ("ax-caret", "jump-home")]:
                for action in study["ACTIONS"]:
                    source = stale if action == step else action
                    (path/(action+".png")).write_bytes((folder/(source+".png")).read_bytes())
                with self.subTest(step=step), self.assertRaises(AssertionError):
                    study["check_actions"](path, 1, "light", frames)


class EditingTest(unittest.TestCase):
    folder = study["REFERENCE"]/"editing/light/gpui"

    def test_undo_requires_a_painted_selection(self):
        stale = study["read"](self.folder/"redo-edit.png", 2, metal=True)
        with self.assertRaises(AssertionError):
            study["measure"](stale, 2, "light", "undo-edit", study["EDITING"])

    def test_redo_after_new_edit_must_leave_the_new_text(self):
        text = (self.folder/"states.txt").read_text()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path/"states.txt").write_text(text.replace("stale-redo name=lake k", "stale-redo name=lake la"))
            with self.assertRaises(AssertionError):
                study["check_trace"](path, study["EDITING"])

    def test_reverse_drag_requires_the_left_caret(self):
        source = study["REFERENCE"]/"editing/linux/light/x11-1/accessibility.json"
        tree = json.loads(source.read_text())
        tree["drag-left"]["name"]["caret"] = 9
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path/"accessibility.json").write_text(json.dumps(tree))
            with self.assertRaises(AssertionError):
                study["check_accessibility"](path, study["EDITING"])


class TypographyTest(unittest.TestCase):
    root = study["REFERENCE"]/"typography"

    def test_mean_improvement_cannot_hide_a_large_error_or_a_mismatched_font(self):
        before = json.loads((self.root/"before/light/results.json").read_text())
        for key, value in [("max_selection_edge_error_pt", 4), ("max_text_edge_error_pt", 5),
                           ("mean_absolute_delta_pt", 3), ("resolved_font", "Other")]:
            after = json.loads((self.root/"linux/light/results.json").read_text())
            row = after["wayland-2"]
            (row if key == "resolved_font" else row["score"])[key] = value
            with self.subTest(key=key), self.assertRaises(AssertionError):
                study["check_typography"](after, before)

    def test_a_third_regression_fails_even_when_the_aggregate_improves(self):
        before = json.loads((self.root/"before/light/results.json").read_text())
        after = json.loads((self.root/"linux/light/results.json").read_text())
        after["x11-1"]["score"]["right_edge_delta_pt"]["city"] = 3
        with self.assertRaises(AssertionError):
            study["check_typography"](after, before)

    def test_old_word_gap_fails_the_field_comparison(self):
        mac = json.loads((study["REFERENCE"]/"results.json").read_text())["light"]
        trial = mac["gpui"]
        trial["select-word"]["selection_pt"][1] = 119.5
        with self.assertRaises(AssertionError):
            study["compare"](mac["swiftui"], trial)
