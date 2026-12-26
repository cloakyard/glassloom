import json
from pathlib import Path
import runpy
import tempfile
import unittest

from PIL import Image

HERE = Path(__file__).resolve().parent
capture = runpy.run_path(str(HERE / "review-scroll-tracking.py"))["capture"]
CASE = "testScrollTracking"


class ScrollReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        archive = HERE.parent / "evidence/interaction/apple-27/catalog/scroll-tracking/iPhone.json"
        self.report = json.loads(archive.read_text())
        names = [f"{CASE} {control} {state}" for control in ("Toggle", "Picker", "Slider")
                 for state in ("up 80 ms.png", "up 720 ms.png", "changed.png")]
        names.append(f"{CASE} All values restored.png")
        for mode, run in self.report["modes"].items():
            run["conditions"][CASE].update(width=8, height=12, scale=2)
            folder = self.root / mode
            folder.mkdir()
            for file in names:
                Image.new("RGB", (16, 24)).save(folder / file)
        (self.root / "screenshots.json").write_text(json.dumps(dict(light=names, dark=names)))

    def read(self):
        (self.root / "interactions.json").write_text(json.dumps(self.report))
        return capture(self.root, "iPhone")

    def test_leftward_recovery_only_has_a_binding_record(self):
        studies = self.read()
        for study in studies.values():
            self.assertEqual(len(study["images"]), 10)
            for row in study["rows"]:
                if row["phase"] == "left":
                    self.assertNotIn("image", row)
                else:
                    self.assertIn(row["image"], study["images"])

    def test_wrong_scale_or_unmatched_drag_is_rejected(self):
        self.report["modes"]["dark"]["conditions"][CASE]["scale"] = 3
        with self.assertRaisesRegex(ValueError, "scale"):
            self.read()
        self.report["modes"]["dark"]["conditions"][CASE]["scale"] = 2
        self.report["modes"]["dark"]["tracking"][1]["to"][1] += 20
        with self.assertRaisesRegex(ValueError, "Unmatched"):
            self.read()
