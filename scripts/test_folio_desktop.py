"""Regression checks for focus, gesture delivery and independent Folio evidence."""
import json
from pathlib import Path
import runpy
import shutil
import tempfile
import unittest

FOLIO = runpy.run_path(str(Path(__file__).with_name("verify-folio-desktop.py")))
ARCHIVE = FOLIO["ARCHIVE"]


class FolioDesktop(unittest.TestCase):
    def setUp(self):
        self.folder = ARCHIVE / "mac/light"
        self.rows = FOLIO["read"](self.folder / "states.json")
        self.steps = {row["step"]: row for row in self.rows}

    def reject(self, step, reason):
        row = self.steps[step]
        with self.assertRaisesRegex(AssertionError, reason):
            FOLIO["check_peers"](row, "mac", row["state"])

    def test_orphaned_rename_focus(self):
        for platform, host in (("mac", "mac"), ("debian", "ubuntu")):
            for row in FOLIO["read"](ARCHIVE / f"{platform}-before.json"):
                with self.subTest(platform=platform, step=row["step"]):
                    state = row["state" if host == "mac" else "status"]
                    with self.assertRaisesRegex(AssertionError, "focus"):
                        FOLIO["check_peers"](row, host, state)

    def test_ambiguous_recent(self):
        for node in self.steps["occupied"]["ax"]:
            if node["label"].startswith("2.txt"):
                node["label"] = "2.txt"
        self.reject("occupied", "mounted peers")

    def test_same_name_wrong_preview(self):
        rows = FOLIO["read"](ARCHIVE / "windows/states.json")
        row, = [r for r in rows if r["step"] == "archiveRow"]
        preview, = [p for p in row["peers"] if p["name"] == "Route, timing and supplies"]
        preview["name"] = "Today's observations"
        with self.assertRaisesRegex(AssertionError, "accessible labels"):
            FOLIO["check_peers"](row, "windows", row["status"])

    def test_missing_toggle(self):
        node, = [p for p in self.steps["mark"]["ax"] if p["label"] == "River.txt"]
        node["value"] = 0
        self.reject("mark", "checked")

    def test_empty_paste_enabled(self):
        node, = [p for p in self.steps["empty"]["ax"] if p["label"] == "Paste"]
        node["enabled"] = True
        self.reject("empty", "enabled")

    def test_overlapping_actions(self):
        peers = {node["label"]: node for node in self.steps["start"]["ax"]}
        peers["Notes"]["frame"] = peers["Plan"]["frame"]
        self.reject("start", "overlap")

    def reject_run(self, reason, files=None):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "light"
            dest.mkdir()
            for image in self.folder.glob("*.png"):
                shutil.copyfile(image, dest / image.name)
            (dest / "states.json").write_text(json.dumps(self.rows))
            disk = files if files is not None else FOLIO["read"](self.folder / "disk.json")
            (dest / "disk.json").write_text(json.dumps(disk))
            with self.assertRaisesRegex(AssertionError, reason):
                FOLIO["grade"](dest, "mac")

    def test_overwritten_move(self):
        files = FOLIO["read"](self.folder / "disk.json")
        files["Archive/2.txt"] = files["Shelf/2.txt"]
        self.reject_run("file bytes", files)

    def test_delivery_after_drag(self):
        self.steps["cancelPaste"]["state"]["pastes"] += 1
        self.reject_run("cancelPaste")

    def test_stale_saved_frame(self):
        self.steps["saved"]["image"] = self.steps["plan"]["image"]
        self.reject_run("paint")

    def test_stuck_press(self):
        self.steps["held"]["image"] = self.steps["hold"]["image"]
        self.reject_run("stuck highlight")


if __name__ == "__main__":
    unittest.main()
