import json
from pathlib import Path
import runpy
import tempfile
import unittest

from PIL import Image

HERE = Path(__file__).resolve().parent
review = runpy.run_path(str(HERE / "review-scroll-tracking.py"))
capture = review["capture"]
CASE = "testScrollTracking"


class ScrollReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        archive = HERE.parent / "evidence/interaction/apple-27/catalog/scroll-tracking/iPhone.json"
        self.report = json.loads(archive.read_text())
        self.study = {name: dict(window=run["conditions"][CASE].copy()) for name, run in self.report["modes"].items()}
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

    def test_timing_requires_matching_conditions_and_delivered_samples(self):
        timing = HERE.parent / "evidence/interaction/apple-27/catalog/scroll-timing"
        study = self.study
        review["add_timing"](study, timing / "iPhone.json", "iPhone")
        review["add_timing"](study, timing / "iPhone-speed.json", "iPhone", speeds=True)
        self.assertEqual([len(study[m]["timing"]) for m in ("light", "dark")], [50, 38])
        study["light"]["window"]["reduceMotion"] = True
        with self.assertRaisesRegex(ValueError, "conditions"):
            review["add_timing"](study, timing / "iPhone.json", "iPhone")

    def test_timing_image_requires_exactly_one_attachment(self):
        timing = HERE.parent / "evidence/interaction/apple-27/catalog/scroll-timing/iPhone.json"
        run = json.loads(timing.read_text())
        path = self.root / "interactions.json"
        path.write_text(json.dumps(run))
        row = run["modes"]["light"]["tracking"][0]
        name = f'testScrollTiming {row["control"]} up {row["holdMs"]} ms.png'
        for files in ([], [name, name]):
            (self.root / "screenshots.json").write_text(json.dumps(dict(light=files)))
            with self.assertRaisesRegex(ValueError, "Missing or duplicate"):
                review["add_timing"](self.study, path, "iPhone", screenshots=True)

    def test_browser_join_preserves_differences_and_rejects_invalid_input(self):
        native = self.report["modes"]["light"]["tracking"]
        samples = [dict(name=r["control"], phase=r["phase"], holdMs=r["holdMs"],
                        before=[0, 1, 50], after=[0, 1, 50], scroll=132,
                        ended="pointercancel", multi=False, trusted=True, hit=True) for r in native]
        path = self.root / "web.json"

        def read():
            path.write_text(json.dumps(dict(input="Chromium Input.dispatchTouchEvent",
                                             version="glassloom-0123456789abcdef",
                                             chromium="test", samples=samples)))
            return review["browser_run"](path, native)

        # The baseline scrolled even on the slider thumb. Keep that observable.
        self.assertEqual(read()["rows"][8]["scroll"], 132)
        samples[-1]["trusted"] = False
        with self.assertRaisesRegex(ValueError, "Invalid Web"):
            read()
        samples.pop()
        with self.assertRaisesRegex(ValueError, "Unmatched Web"):
            read()
