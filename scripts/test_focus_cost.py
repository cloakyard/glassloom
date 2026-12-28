"""Reject incomplete timings, changed binaries and unmatched presentation workloads."""
import json
from pathlib import Path
import runpy
import shutil
import tempfile
import unittest

cost = runpy.run_path(str(Path(__file__).with_name("verify-focus-cost.py")))


class FocusCostTests(unittest.TestCase):
    def setUp(self):
        self.log = []
        for windows in (0, 2):
            for handles in (1, 24, 256, 1000, 4096):
                for case in ("update", "effects", "release", "batch"):
                    count = 100 if handles >= 1000 and case == "effects" else 1000
                    self.log.extend(f"{windows},{handles},{case},{count},{count * i}" for i in range(1, 10))
        self.log.append("focus lifecycle passed")

    def test_normalize_batches_before_comparing(self):
        rows = cost["parse"](self.log)
        self.assertEqual(len(rows), 40)
        self.assertEqual(set(rows.values()), {5})

    def test_missing_lifecycle_or_timing_batch(self):
        for line in (-1, -2, 1):
            log = self.log.copy()
            log.pop(line)
            with self.assertRaises((AssertionError, ValueError)):
                cost["parse"](log)

    def test_reject_wrong_work_units(self):
        for entry in ("0,1,update,100,10", "0,1,update,1000,0", "2,1,update,1000,150"):
            with self.assertRaises(AssertionError):
                cost["parse"]([entry, *self.log[1:]])

    def test_check_build_and_capture_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for path in cost["STUDY"].glob("*.txt"):
                shutil.copy(path, root)
            receipts = root / "captures.json"
            records = json.loads((cost["STUDY"] / receipts.name).read_text())
            for key, replacement in (("file", "2-after.txt"), ("sha256", "0"*64),
                                     ("binary", records[0]["binary"])):
                with self.subTest(key=key), self.assertRaises(AssertionError):
                    receipts.write_text(json.dumps([records[0], {**records[1], key: replacement}, *records[2:]]))
                    cost["grade"](root)

    def test_matched_metal_repeat(self):
        original, repeat = (json.loads((cost["STUDY"] / name / "results.json").read_text())
                            for name in ("metal", "repeat"))
        for key in ("probes", "conditions", "warmup_updates", "idle_ms"):
            self.assertEqual(original[key], repeat[key], key)
        for a, b in zip(original["runs"], repeat["runs"], strict=True):
            for key in ("order", "build", "width", "height", "controls", "mode", "target_hz",
                        "updates", "lenses", "copies", "pixels_per_draw"):
                self.assertEqual(a[key], b[key], key)
