"""Protect the distinction between a resumed press and a subsequent click."""
import json
from pathlib import Path
import runpy
import shutil
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
verify = runpy.run_path(str(HERE/"verify-button-interruptions.py"))
DATA = HERE.parent/"evidence/interaction/button/interruptions"


class InterruptedButton(unittest.TestCase):
    def setUp(self):
        self.path = DATA/"light/gpui"
        self.rows = json.loads((self.path/"interruptions.json").read_text())["phases"]

    def test_original_and_replacement_have_different_release_contracts(self):
        releases = verify["actions"](self.rows, False)
        self.assertTrue(releases["reenabled"])
        self.assertTrue(releases["steady"])
        self.assertFalse(releases["reinserted"])
        self.assertFalse(releases["outside"])

    def test_failed_window_handoff(self):
        self.rows["window-interrupted"]["key"] = 1
        with self.assertRaises(AssertionError):
            verify["actions"](self.rows, False)

    def test_fresh_click_cannot_make_up_for_a_missed_release(self):
        self.rows["steady-released"]["actions"] -= 1
        with self.assertRaises(AssertionError):
            verify["actions"](self.rows, False)

    def test_double_click_rejected(self):
        self.rows["reinserted-done"]["actions"] += 1
        with self.assertRaises(AssertionError):
            verify["actions"](self.rows, False)

    def test_stuck_face_after_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            shutil.copytree(self.path, path, dirs_exist_ok=True)
            names = [name for name, _, _ in verify["sequence"](False)]
            ids = json.loads((path/"frames.json").read_text())
            ids[names.index("window-released")] = ids[names.index("window-held")]
            (path/"frames.json").write_text(json.dumps(ids))
            with self.assertRaises(AssertionError):
                verify["grade"](path, "light")

    def test_linux_disabled_button_cannot_keep_its_accessible_action(self):
        data = json.loads((DATA/"linux/light/x11-1/focus.json").read_text())
        rows = {row["name"]: row for row in data["phases"]}
        rows["steady-interrupted"]["route_actions"] = ["click"]
        with self.assertRaises(AssertionError):
            verify["actions"](rows, True)


if __name__ == "__main__":
    unittest.main()
