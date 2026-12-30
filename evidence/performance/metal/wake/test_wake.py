"""Verify restart sampling against real traces, including failure cases."""
from base64 import b64decode, b64encode
import json
from pathlib import Path
import runpy
import unittest

HERE = Path(__file__).resolve().parent
study = runpy.run_path(str(HERE / "check.py"))
from presentation_trace import report


class Wake(unittest.TestCase):
    def setUp(self):
        self.trace = json.loads((HERE / "live/reverse-1920-sampled-120-before.json").read_text())
        self.samples = self.trace["window_samples"]
        self.start = self.trace["wheel_queued"][72][1]
        self.first = next(i for i, row in enumerate(self.samples) if row[0] > self.start)

    def test_stationary_conversion_and_missing_receipt(self):
        observation = report(self.trace, 73)
        result = observation["window_restart"]
        self.assertEqual(result["changed_stationary"], 1)
        self.assertEqual(result["offset_px"], 2)
        self.assertEqual(result["sample_step"], 73)
        self.assertEqual(result["metal_step"], 77)
        self.assertIn(73, observation["measured"]["missing"])
        self.assertEqual(result["sampled_step_receipt"], "skipped")

    def test_zero_motion(self):
        del self.samples[self.first+1:]
        with self.assertRaisesRegex(ValueError, "No displacement"):
            report(self.trace)

    def test_one_pixel_is_not_a_step(self):
        row = b64decode(self.samples[0][2])
        self.samples[self.first][2] = b64encode(row[1:]+row[-1:]).decode()
        with self.assertRaisesRegex(AssertionError, "Ambiguous"):
            report(self.trace)

    def test_flat_reference(self):
        for row in self.samples[:self.first]:
            row[2] = b64encode(bytes(704)).decode()
        with self.assertRaisesRegex(AssertionError, "Ambiguous"):
            report(self.trace)

    def test_shifted_hold(self):
        self.samples[0][2] = self.samples[-1][2]
        with self.assertRaisesRegex(AssertionError, "before restart"):
            report(self.trace)

    def test_no_history(self):
        del self.samples[:self.first-2]
        with self.assertRaisesRegex(AssertionError, "history"):
            report(self.trace)

    def test_future_sample(self):
        self.samples[0][1] = self.samples[0][0] - 1
        with self.assertRaisesRegex(AssertionError, "order"):
            report(self.trace)

    def test_unexpected_stream_or_transaction(self):
        for mode, build in (("plain", "before"), ("sampled", "after")):
            with self.subTest(mode=mode), self.assertRaises(AssertionError):
                study["measure"](self.trace, mode, 120, build, {})

    def test_unsampled_does_not_guess(self):
        del self.trace["window_samples"]
        self.assertNotIn("window_restart", report(self.trace, 73))


if __name__ == "__main__":
    unittest.main()
