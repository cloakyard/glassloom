"""Reject mismatched screens, host transitions and accessibility snapshots."""
import json
from pathlib import Path
import runpy
import shutil
import tempfile
import unittest

study = runpy.run_path(str(Path(__file__).with_name("verify-search-guests.py")))
guests = study["BASE"] / "search-comparison/guests"


class GuestSearchTests(unittest.TestCase):
    def fixture(self, guest):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        shutil.copytree(guests / guest, root, dirs_exist_ok=True)
        return root

    def test_hidden_action_that_still_activated(self):
        mode = "key-de-320"
        root = self.fixture("ubuntu")
        # Keep the successful callback and accessible focus, but substitute the
        # actual unscrolled pixels from the regression.
        shutil.copyfile(guests / "focus/before/de-below.png", root / mode / "below.png")
        with self.assertRaisesRegex(AssertionError, "key-de-320/below.png"):
            study["verify"](root)

    def test_focus_return_without_text_input(self):
        self.damage("windows", "normal-ar-820", "edit",
                    lambda row: row["peers"][0].update(value=""))

    def test_replacement_submitted_on_stale_release(self):
        self.damage("ubuntu", "water", "late",
                    lambda row: row.update(status=row["status"].replace("submits=2", "submits=3")))

    def test_missing_highlight_in_accessibility_tree(self):
        def deselect(row):
            for peer in row["peers"]:
                if peer["role"] == "ListItem":
                    peer["selected"] = False

        self.damage("windows", "water", "unchanged", deselect)

    def damage(self, guest, mode, step, mutate):
        root = self.fixture(guest)
        path = root / mode / "states.json"
        states = json.loads(path.read_text())
        mutate(next(r for r in states if r["step"] == step))
        path.write_text(json.dumps(states))
        with self.assertRaisesRegex(AssertionError, f"{mode}/{step}.png"):
            study["verify"](root)
