"""Reject a stale peer, incorrect model rollback, missing arrow or stale preview."""

import runpy
import unittest
from pathlib import Path

study = runpy.run_path(str(Path(__file__).with_name("verify-desktop-palette.py")))
root = study["ARCHIVE"]


class DesktopPaletteTests(unittest.TestCase):
    def row(self, step):
        rows = study["BASE"]["read"](root / "dark/states.json")
        return next(r for r in rows if r["step"] == step)

    def test_cancel_drops_replacement_alpha(self):
        frame = self.row("host-cancel")
        frame["state"]["selection"][3] = 255
        with self.assertRaises(AssertionError):
            study["controls"](frame)

    def test_missed_focus_restoration(self):
        frame = self.row("rollback")
        for item in frame["ax"]:
            item["focused"] = False
        with self.assertRaises(AssertionError):
            study["controls"](frame)

    def test_rgb_editor_exposes_hidden_opacity(self):
        frame = self.row("rgb")
        frame["ax"].append(
            next(p for p in self.row("opacity")["ax"] if p["label"] == "Opacity")
        )
        with self.assertRaises(AssertionError):
            study["controls"](frame)

    def test_missing_attachment(self):
        closed = study["BASE"]["frame"](root / "dark/start.png")
        with self.assertRaisesRegex(AssertionError, "missing attachment"):
            study["widths"](study["strip"](closed, "above"), 2)

    def test_wrong_preview(self):
        opaque = study["BASE"]["frame"](root / "light/red.png")
        with self.assertRaises(AssertionError):
            study["compare_swatch"](opaque, root / "swiftui", "light", "half")
