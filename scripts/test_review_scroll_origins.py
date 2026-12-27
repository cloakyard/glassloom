import copy
import json
from pathlib import Path
import runpy
import tempfile
import unittest

from PIL import Image

HERE = Path(__file__).resolve().parent
review = runpy.run_path(str(HERE / "review-scroll-origins.py"))
ARCHIVE = HERE.parent / "evidence/interaction/apple-27/catalog/scroll-origins"
CASE = "testScrollOrigins"


class ScrollOriginTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.input = self.folder / "trace.json"
        self.current = json.loads((review["WEB"] / "current.json").read_text())
        self.native = json.loads((ARCHIVE / "iPhone.json").read_text())
        self.rows = self.native["modes"]["light"]["tracking"]
        for row in self.rows:
            row["before"] = review["binding"](row["before"])

    def test_collect_disagreements(self):
        old = review["web_run"](review["WEB"] / "earlier.json", [self.rows])
        self.assertNotEqual(old["rows"][1]["after"], review["binding"](self.rows[1]["after"]))
        self.assertEqual(len(old["rows"]), 16)

    def test_bad_start_or_timing(self):
        for key, bad in [("trusted", False), ("hitZone", "OffThumb"), ("from", .25),
                         ("dy", -40), ("panMs", 151), ("earlyActions", 1)]:
            data = copy.deepcopy(self.current)
            data["samples"][0][key] = bad
            self.input.write_text(json.dumps(data))
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "OffRail up"):
                review["web_run"](self.input, [self.rows])

    def test_keep_setup_and_reset_separate(self):
        for key in ("setup", "reset"):
            data = copy.deepcopy(self.current)
            sample = next(r for r in data["samples"] if key in r)
            del sample[key]
            self.input.write_text(json.dumps(data))
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "Unmatched"):
                review["web_run"](self.input, [self.rows])

    def test_every_device_is_paired(self):
        different = copy.deepcopy(self.rows)
        different[5]["before"] = [0, 0, 50]
        with self.assertRaisesRegex(ValueError, "Near right"):
            review["web_run"](review["WEB"] / "current.json", [self.rows, different])

    def test_misplaced_attachment(self):
        native = json.loads((ARCHIVE / "iPhone.json").read_text())
        (self.folder / "interactions.json").write_text(json.dumps(native))
        name = f"{CASE} OffRail up 80 ms.png"
        (self.folder / "screenshots.json").write_text(json.dumps({"light": [name]}))
        (self.folder / "light").mkdir()
        Image.new("RGB", (16, 24)).save(self.folder / "light" / name)
        with self.assertRaisesRegex(ValueError, "Wrong attachment"):
            review["read_run"](self.folder, "iPhone")
        window = native["modes"]["light"]["conditions"][CASE]
        size = tuple(round(window[k] * window["scale"]) for k in ("width", "height"))
        Image.new("RGB", size).save(self.folder / "light" / name)
        with self.assertRaisesRegex(ValueError, "Unexpected visible selection"):
            review["read_run"](self.folder, "iPhone")


if __name__ == "__main__":
    unittest.main()
