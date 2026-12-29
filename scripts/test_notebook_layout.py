"""Make sure model, pixels and accessibility corroborate one another."""

import copy
import runpy
import unittest
from pathlib import Path

study = runpy.run_path(str(Path(__file__).with_name("verify-notebook-layout.py")))


class NotebookLayoutTests(unittest.TestCase):
    def change(self, mode, step, edit, host="windows"):
        folder = study["ARCHIVE"] / host / mode
        rows = study["read"](folder / "states.json")
        row = copy.deepcopy(next(r for r in rows if r["step"] == step))
        case = next(c for c in study["plan"]() if c["mode"] == mode)
        check = study["check_row"]
        check(row, case, False)
        edit(row)
        with self.assertRaises(AssertionError):
            check(row, case, False)

    def test_restoration_keeps_the_actual_opener(self):
        self.change("restored", "back", lambda r: r["status"].update(focus="title"))

    def test_hidden_slot_keeps_its_identity(self):
        self.change(
            "regular",
            "hideSystem",
            lambda r: r["status"]["layout"].update(detail="label"),
        )

    def test_relaunch_preserves_placement(self):
        self.change(
            "compact", "reopen", lambda r: r["status"]["layout"].update(leading=False)
        )

    def test_compact_panel_replaces_the_main_pane(self):
        self.change(
            "compact", "compact", lambda r: r["peers"].append({"name": "Field Notes"})
        )

    def test_hidden_toolbar_cannot_be_edited(self):
        self.change(
            "regular",
            "disabled",
            lambda r: next(
                x for x in r["peers"] if x["name"] == "Customize Toolbar…"
            ).update(enabled=True),
        )

    def test_slider_peer_reports_actual_value(self):
        self.change(
            "regular",
            "changed",
            lambda r: next(
                x for x in r["peers"] if x["name"] == "Glass strength"
            ).update(value=0.5),
            "linux",
        )

    def test_visible_controls_cannot_overlap(self):
        self.change(
            "regular",
            "move",
            lambda r: next(x for x in r["peers"] if x["name"] == "Reset").update(
                bounds=[190, 114, 45, 28]
            ),
        )

    def test_wrong_edge_fails_even_if_state_is_correct(self):
        self.change(
            "regular",
            "leading",
            lambda r: next(x for x in r["peers"] if x["name"] == "Inspector").update(
                bounds=[700, 68, 90, 28]
            ),
        )


if __name__ == "__main__":
    unittest.main()
