"""Reject stale SwiftUI artwork and incomplete Web preview reports."""
import json
from pathlib import Path
import runpy
from shutil import copyfile
import tempfile
import unittest

study = runpy.run_path(str(Path(__file__).with_name("verify-share-preview.py")))
archive = study["ROOT"]


class SharePreviewTests(unittest.TestCase):
    def test_wrong_artwork_and_duplicate_fallback(self):
        measure = study["measure"]
        source = archive / "iPhone/dark"
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "iPhone/dark"
            target.mkdir(parents=True)
            for f in source.iterdir():
                copyfile(f, target / f.name)
            measure("iPhone", "dark", Path(tmp))
            for slot, replacement in [("both", "image"), ("url", "text")]:
                with self.subTest(slot=slot):
                    tile = target / (slot + ".png")
                    copyfile(source / (replacement + ".png"), tile)
                    with self.assertRaises(AssertionError):
                        measure("iPhone", "dark", Path(tmp))
                    copyfile(source / tile.name, tile)

    def test_missing_duplicate_or_stale_browser_checks(self):
        rows = (archive / "web.jsonl").read_text().splitlines()
        wrong = json.loads(rows[0])
        next(row for row in wrong["checks"] if row["scenario"] == "both")["kind"] = "image"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "web.jsonl"
            for name, variant in [("missing", rows[:-1]), ("duplicate", rows + rows[:1]),
                                  ("reversed", [json.dumps(wrong), *rows[1:]])]:
                with self.subTest(name=name):
                    path.write_text("\n".join(variant))
                    with self.assertRaises((AssertionError, KeyError)):
                        study["grade"](path)


if __name__ == "__main__":
    unittest.main()
