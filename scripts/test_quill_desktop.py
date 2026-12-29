"""Reject stale editor state, native peers and field pixels independently."""
import copy
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, "path", [str(Path(__file__).resolve().parent), *sys.path]):
    study = runpy.run_path(str(Path(__file__).with_name("verify-quill-desktop.py")))


class QuillStudy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = study["ARCHIVE"] / "mac/light"
        cls.rows = {row["step"]: row for row in study["read"](cls.folder / "states.json")}

    def reject_document(self, step, **changes):
        states = {name: row["state"] for name, row in self.rows.items()}
        states[step] = dict(states[step], **changes)
        with self.assertRaises(AssertionError):
            study["check_document"](states)

    def test_lost_non_bmp_selection(self):
        self.reject_document("grapheme", selection=[57, 60])

    def test_truncated_drag(self):
        self.reject_document("release", selection=[0, 25])

    def test_plain_instead_of_rich_clipboard(self):
        self.reject_document("richPaste", spans=self.rows["style"]["state"]["spans"])

    def test_history_lost_after_replacing_text(self):
        self.reject_document("hill", history=[False, False])

    def test_mixed_off(self):
        self.reject_document("mixed", states=self.rows["title"]["state"]["states"])

    def test_wrong_undo_target(self):
        state = dict(self.rows["fieldUndo"]["state"], fields=self.rows["fieldRedo"]["state"]["fields"])
        with self.assertRaises(AssertionError):
            study["check_fields"]("fieldUndo", state, "mac")

    def reject_peer(self, step, label, **changes):
        row = copy.deepcopy(self.rows[step])
        next(p for p in row["ax"] if p["label"] == label).update(changes)
        with self.assertRaises(AssertionError):
            study["check_peers"](step, row["state"], row["ax"], "mac")

    def test_focus_stayed_in_editor(self):
        self.reject_peer("replacebox", "Notes", focused=True)

    def test_stale_native_selection(self):
        self.reject_peer("undoemoji", "Notes", selection=[58, 58])

    def test_mixed_native_value(self):
        self.reject_peer("mixed", "Bold", value=0)

    def test_incorrect_guest_command_value(self):
        rows = study["read"](study["ARCHIVE"] / "windows/quill/states.json")
        row = next(r for r in rows if r["step"] == "under")
        next(p for p in row["peers"] if p["name"] == "Underline")["selected"] = False
        with self.assertRaises(AssertionError):
            study["check_peers"]("under", row["status"], row["peers"], "windows")

    def test_italic_requires_a_rendered_face(self):
        folder = study["ARCHIVE"] / "debian-before"
        before, after = study["read"](folder / "states.json")
        self.assertEqual(before["status"]["states"][1], "Off")
        self.assertEqual(after["status"]["states"][1], "On")

        def read(name):
            return study["MODEL"]["rgb"](folder / f"{name}.png")

        with self.assertRaisesRegex(AssertionError, "italic.*0.0"):
            study["italic_area"](read, 1)

    def test_bold_requires_different_pixels_even_when_checked(self):
        folder = study["ARCHIVE"] / "ubuntu-before"
        rows = study["read"](folder / "states.json")
        for row in rows:
            state = row["status"]
            self.assertEqual(study["commands"](state), state["states"][:4])
            study["check_peers"](row["step"], state, row["peers"], "ubuntu")

        def read(name):
            return study["MODEL"]["rgb"](folder / f"{name}.png")

        for a, b in [("title", "bold"), ("mixed", "uniform")]:
            self.assertEqual(study["difference"](read, 1, a, b, (34, 116, 156, 156)), 0)
        with self.assertRaisesRegex(AssertionError, "bold.*0.0"):
            study["paint"](read, 1, False)

    def test_stuck_outline(self):
        def read(name):
            row = self.rows["round" if name == "capsule" else name]
            return study["MODEL"]["rgb"](self.folder / row["image"])

        with self.assertRaisesRegex(AssertionError, "capsule"):
            study["paint"](read, 2, False)


if __name__ == "__main__":
    unittest.main()
