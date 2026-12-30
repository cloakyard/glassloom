"""Guard against stale, mislabeled and misregistered fractional motion evidence."""
import json
from pathlib import Path
import runpy
import unittest

import numpy as np

study = runpy.run_path(str(Path(__file__).with_name("verify-default-fractional.py")))
folder = study["HERE"]


class FractionalMotion(unittest.TestCase):
    def setUp(self):
        self.series = json.loads((folder / "capture.json").read_text())["dark"]
        self.trace = self.series["ungated"]["metadata"]

    def test_retries_are_only_for_the_previous_pose(self):
        result = study["timing"](self.trace, "dark", True)
        entry = self.trace["steps"][1]
        # Inject a previous-tag poll even when the machine never needs a retry.
        entry["reads"] = [entry["reads"][-1]]
        sent = entry["sent"]
        entry["reads"].insert(0, [sent, sent, sent, study["tag"](0)])
        retried = study["timing"](self.trace, "dark", True)
        self.assertGreaterEqual(retried["stale_first_reads"], max(1, result["stale_first_reads"]))
        entry["reads"][0][3] = entry["reads"][-1][3]
        with self.assertRaises(AssertionError):
            study["timing"](self.trace, "dark", True)

    def test_missing_settle_and_out_of_order_reads(self):
        for field, value in (("settled", 0), ("sent", float("nan")), ("reads", [])):
            with self.subTest(field=field):
                step = self.trace["steps"][1]
                original = step[field]
                step[field] = value
                with self.assertRaises(AssertionError):
                    study["timing"](self.trace, "dark", True)
                step[field] = original

    def test_capture_settings_and_order(self):
        apple = self.series["apple"]["metadata"]
        study["conditions"](apple, "dark", True)
        for field, value in (("keyWindow", False), ("scale", 1), ("axes", ["y", "x", "xy"]),
                             ("quarterSteps", list(reversed(study["STEPS"])))):
            with self.subTest(field=field), self.assertRaises(AssertionError):
                study["conditions"]({**apple, field: value}, "dark", True)

    def test_wrong_axis_frozen_and_missed_return(self):
        frames = study["read"](folder, "windows", "dark", self.series["windows"]["order"])["x"]
        check = study["trajectory"]
        self.assertEqual(check(frames, "x", False), 17)
        with self.assertRaises(AssertionError):
            check(frames, "y", False)
        with self.assertRaises(AssertionError):
            check(np.zeros_like(frames), "x", False)
        frames[-1] = frames[-2]
        with self.assertRaises(AssertionError):
            check(frames, "x", False)

    def test_atlas_order_and_hashes(self):
        keys = self.series["metal"]["order"]
        keys[0], keys[1] = keys[1], keys[0]
        with self.assertRaises(AssertionError):
            study["read"](folder, "metal", "dark", keys)

    def test_native_holds_count_in_the_overall_error(self):
        native = np.array([[0, 0, 0], [1, 1, 1], [1, 1, 1]])
        actual = np.array([[0, 0, 0], [1, 1, 1], [2, 2, 2]])
        result = study["response"](actual, native, 1)
        self.assertEqual(result["reference_moves"], 1)
        self.assertEqual(result["beats_frozen_count"], 1)
        self.assertFalse(result["beats_frozen"])


if __name__ == "__main__":
    unittest.main()
