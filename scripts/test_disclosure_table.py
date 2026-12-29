"""Reject quiet regressions in a nested table replay."""

import json
import runpy
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

STUDY = runpy.run_path(str(Path(__file__).with_name("verify-disclosure-table.py")))
ARCHIVE = STUDY["ARCHIVE"]


class DisclosureTable(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.expected = dict(STUDY["expected"]())
        cls.plan = STUDY["plan"]()[0]
        cls.windows = ARCHIVE / "windows/table"
        cls.mac = ARCHIVE / "mac/dark"

    @staticmethod
    def frame(folder, step):
        frames = json.loads((folder / "states.json").read_text())
        return next(row for row in frames if row["step"] == step)

    def test_every_input_has_one_observation(self):
        self.assertEqual([line.split()[0] for line in self.plan["steps"]], list(self.expected))
        self.assertEqual(self.expected["reset"], self.expected["final"])
        self.assertEqual(self.expected["ordered"]["current"], 5)

    def test_collapsed_focus_cannot_disappear_or_select_the_parent(self):
        for step in ("collapse", "hide", "root"):
            for flag in (2, 3):
                outline = self.frame(self.mac, step)["state"]["outline"]
                (focused,) = [row for row in outline["rows"] if row[3]]
                focused[flag] = not focused[flag]
                with self.assertRaises(AssertionError):
                    STUDY["mac_peers"](outline, self.expected[step])

    def test_row_after_deletion_must_be_reachable(self):
        outline = self.frame(self.mac, "removed")["state"]["outline"]
        outline["visible"].pop(3)
        with self.assertRaises(AssertionError):
            STUDY["mac_peers"](outline, self.expected["removed"])

    def test_guest_disclosure_must_report_direction_and_indent(self):
        for key, value in (("name", "Collapse Live"), ("bounds", [10, 145, 15, 24])):
            peers = self.frame(self.windows, "collapse")["peers"]
            next(p for p in peers if p["name"] == "Expand Live")[key] = value
            with self.assertRaises(AssertionError):
                STUDY["guest_peers"](peers, self.expected["collapse"], "windows", "collapse")

    def test_guest_grid_focus_and_selection_are_both_checked(self):
        for role, prop in (("TreeItem", "selected"), ("DataGrid", "focused")):
            peers = self.frame(self.windows, "ordered")["peers"]
            next(p for p in peers if p["role"] == role and p[prop])[prop] = False
            with self.assertRaises(AssertionError):
                STUDY["guest_peers"](peers, self.expected["ordered"], "windows", "ordered")

    def test_stale_highlight_after_deletion(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "stale.png"
            with Image.open(self.windows / self.frame(self.windows, "empty")["image"]) as image:
                image.paste((0, 100, 225), (10, 97, 533, 121))
                image.save(path)
            with self.assertRaises(AssertionError):
                STUDY["pixels"](path, self.expected["empty"], 1, False)
