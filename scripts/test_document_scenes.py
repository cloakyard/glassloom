"""Negative controls for Writing Desk window identity, accessibility and visible state."""

import json
import runpy
import shutil
import tempfile
import unittest
from pathlib import Path

CHECK = runpy.run_path(str(Path(__file__).with_name("verify-document-scenes.py")))
ARCHIVE = CHECK["ARCHIVE"]


class DocumentScenes(unittest.TestCase):
    def setUp(self):
        self.source = ARCHIVE / "windows/studio"
        self.rows = CHECK["read"](self.source / "states.json")
        self.win = {r["step"]: r for r in self.rows}

    def reject_identity(self):
        with self.assertRaises(AssertionError):
            CHECK["identity"](self.rows, "windows")

    def test_alias_open_editors(self):
        for s in ("second", "replace", "paste", "undo", "redo", "save", "back"):
            self.win[s]["status"]["window"] = self.win["draft"]["status"]["window"]
        self.reject_identity()

    def test_replace_dirty_instance(self):
        self.win["stillEdited"]["status"]["window"] += 1
        self.reject_identity()

    def test_duplicate_launcher(self):
        self.win["again"]["status"]["windows"] += 1
        self.reject_identity()

    def test_panel_level_and_minimize(self):
        for name, title, key, value in (
            ("panel", "Desk Tools", "level", 0),
            ("shown", "Desk Tools", "hidesOnDeactivate", False),
            ("minimized", "Writing Desk", "minimized", False),
            ("restored", "Writing Desk", "number", 0),
        ):
            with self.subTest(step=name):
                rows = CHECK["read"](ARCHIVE / "mac/light/states.json")
                row = next(r for r in rows if r["step"] == name)
                window = next(w for w in row["native"] if w["title"] == title)
                window[key] = value
                with self.assertRaises(AssertionError):
                    CHECK["identity"](rows, "mac")

    def test_peer_state(self):
        for name, label, key, value in (
            ("disabledKey", "New Draft", "enabled", True),
            ("draft", "Title", "focused", False),
            ("minimized", "Show Writing Desk", "name", "Hide Writing Desk"),
            ("closedDesk", "Show Writing Desk", "bounds", [12, 127, 25, 20]),
            ("stillEdited", "Hide Writing Desk", "name", "Show Writing Desk"),
            ("relaunch", "Open 1", "enabled", False),
            ("closedDesk", "Title", "value", "North"),
            ("undoOne", "Title", "value", ""),
            ("shown", "Glass strength", "value", 0.5),
            ("reviewAgain", "Review", "bounds", [96, 164, 228, 28]),
            ("deleteAsk", "Clear", "enabled", False),
        ):
            with self.subTest(step=name):
                row = self.win[name]
                target = next(p for p in row["peers"] if p["name"] == label)
                target[key] = value
                with self.assertRaises(AssertionError):
                    CHECK["check_tree"](row, "windows")

    def test_visible_result(self):
        # Leave the accessibility output untouched. A stale frame must fail
        # even when the newly focused peer has exactly the expected value.
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for image in self.source.glob("*.png"):
                shutil.copyfile(image, folder / image.name)
            for step, stale in (
                ("decline", "start"),
                ("press", "abort"),
                ("stillEdited", "draft"),
                ("shown", "panel"),
                ("reviewClick", "deleteClick"),
                ("safe", "reviewClick"),
            ):
                with self.subTest(step=step):
                    old = self.win[step]["image"]
                    self.win[step]["image"] = self.win[stale]["image"]
                    (folder / "states.json").write_text(json.dumps(self.rows))
                    with self.assertRaises(AssertionError):
                        CHECK["grade"](folder, "windows")
                    self.win[step]["image"] = old


if __name__ == "__main__":
    unittest.main()
