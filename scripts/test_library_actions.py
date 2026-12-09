"""Reject the wrong row, an implicit destructive action and stale dialog pixels."""

import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest

study = runpy.run_path(str(Path(__file__).with_name("verify-library-actions.py")))
source = study["ARCHIVE"] / "light/gpui"


class LibraryActionTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        for png in source.glob("*.png"):
            (self.path / png.name).symlink_to(png)
        (self.path / "readback.json").symlink_to(source / "readback.json")
        self.raw = json.loads((source / "observations.json").read_text())
        self.states = {s["state"]: s for s in self.raw["states"]}

    def grade(self):
        (self.path / "observations.json").write_text(json.dumps(self.raw))
        return study["grade"](self.path, "gpui", "light", require_pixels=True)

    def test_alert_uses_the_clicked_row(self):
        self.states["other-alert"]["elements"] = self.states["alert"]["elements"]
        with self.assertRaisesRegex(AssertionError, "Review Lagoon"):
            self.grade()

    def test_return_cannot_dismiss_the_destructive_dialog(self):
        self.states["confirmation-return"]["elements"] = self.states["confirmation-cancel"]["elements"]
        with self.assertRaisesRegex(AssertionError, "Remove Larch"):
            self.grade()

    def test_restored_selection_requires_current_pixels(self):
        png = self.path / "navigate.png"
        png.unlink()
        png.symlink_to(source / "removed.png")
        with self.assertRaisesRegex(AssertionError, "stale readback"):
            self.grade()

    def test_linux_alert_focus_has_a_named_target(self):
        linux = study["ARCHIVE"] / "linux/light/x11-1"
        path = self.path / "linux"
        path.mkdir()
        for file in linux.iterdir():
            if file.name != "observations.json":
                (path / file.name).symlink_to(file)
        raw = json.loads((linux / "observations.json").read_text())
        alert = next(s for s in raw["states"] if s["state"] == "alert")
        alert["focusedRole"] = "frame"
        (path / "observations.json").write_text(json.dumps(raw))
        with self.assertRaisesRegex(AssertionError, "focus role"):
            study["grade"](path, "x11-1", "light", require_pixels=True)
