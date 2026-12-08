"""The painted fields must agree with the trace, even while the window rests."""
import json
import runpy
import tempfile
import unittest
from pathlib import Path

study = runpy.run_path(str(Path(__file__).with_name("verify-fields.py")))
ROOT = study["REFERENCE"]/"light/gpui"


def read(name):
    return study["read"](ROOT/(name+".png"), 2, metal=True)


class FieldsTest(unittest.TestCase):
    def test_stale_selection_despite_correct_focus(self):
        for expected, stale in [("previous", "shorten"), ("pair", "collapse"),
                                ("select", "three"), ("submit", "erase"),
                                ("password", "shorten"), ("three", "more")]:
            with self.subTest(expected=expected), self.assertRaises(AssertionError):
                study["measure"](read(stale), 2, "light", expected)

    def test_wrong_mask_spacing(self):
        image = read("three")
        image[270:310, 154:200] = image[270:310, 146:192].copy()
        with self.assertRaises(AssertionError):
            study["measure"](image, 2, "light", "three")

    def test_export_and_extra_submission_are_rejected(self):
        text = (ROOT/"states.txt").read_text()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            for step, old, new in [("blocked-copy", "clip=full", "clip=unexpected"),
                                   ("blocked-cut", "masked=3", "masked=0"),
                                   ("submit", "submits=1", "submits=2")]:
                line = next(s for s in text.splitlines() if s.startswith(step+" "))
                (path/"states.txt").write_text(text.replace(line, line.replace(old, new)))
                with self.subTest(step=step), self.assertRaises(AssertionError):
                    study["check_trace"](path)

    def test_accessible_role_and_focus_are_independent(self):
        source = study["REFERENCE"]/"linux/light/x11-1/accessibility.json"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            for key, value in [("role", "entry"), ("focused", False), ("label_matches", False)]:
                tree = json.loads(source.read_text())
                tree["three"]["password"][key] = value
                (path/"accessibility.json").write_text(json.dumps(tree))
                with self.subTest(key=key), self.assertRaises(AssertionError):
                    study["check_accessibility"](path)
