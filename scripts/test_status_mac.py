"""Reject stale activation, wrong keyboard targets, duplicate action, and bad placement."""

import json
import runpy
import unittest
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

STUDY = runpy.run_path(str(Path(__file__).with_name("verify-status-mac.py")))
ARCHIVE = STUDY["ARCHIVE"]


class StatusReplay(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        for src in ARCHIVE.iterdir():
            if src.is_file():
                copyfile(src, self.folder / src.name)

    def test_failed_activation(self):
        path = self.folder / "glassloom.json"
        after = json.loads(path.read_text())
        before = json.loads((ARCHIVE / "before/glassloom.json").read_text())
        self.assertEqual(before[1]["step"], "menu")
        self.assertNotIn("menu", before[1])
        self.assertEqual(before[1]["focus"], ["AXWindow", "Lightbox"])
        after[1] = before[1]
        path.write_text(json.dumps(after))
        with self.assertRaises(AssertionError):
            STUDY["verify"](self.folder)

    def test_interrupted_focus_or_geometry(self):
        path = self.folder / "glassloom.json"
        text = path.read_text()
        for step, key, wrong in (
            ("cancel", "focus", ["AXWindow", "Lightbox"]),
            ("return-menu", "front", "peer"),
            ("deactivate-panel", "Done", [0, 0, 88, 28]),
            ("advance", "focus", ["AXButton", "Next device"]),
            ("panel", "front", "owner"),
            ("done", "front", "owner"),
            ("active-cancel", "focus", ["AXWindow", ""]),
            ("inline-advance", "focus", ["AXButton", "Next device"]),
            ("inline-panel", "detached", [1089, 35, 288, 162]),
            ("reopen", "detached", [1010, 70, 288, 162]),
            ("refreshed", "Next device", [1107, 149, 100, 28]),
            ("scan", "selected", []),
            ("menu", "menu", [1200, 32, 129, 82]),
        ):
            rows = json.loads(text)
            next(r for r in rows if r["step"] == step)[key] = wrong
            path.write_text(json.dumps(rows))
            with self.subTest(step=step), self.assertRaises(AssertionError):
                STUDY["verify"](self.folder)

    def test_double_action(self):
        with (self.folder / "actions.tsv").open("a") as file:
            file.write("Field record\tScanner\tStandard\t2\n")
        with self.assertRaises(AssertionError):
            STUDY["verify"](self.folder)


if __name__ == "__main__":
    unittest.main()
