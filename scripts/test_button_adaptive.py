"""Negative controls for the adaptive redraw study."""
import runpy
import unittest
from pathlib import Path

verify = runpy.run_path(str(Path(__file__).with_name("verify-button-adaptive.py")))


class AdaptiveTest(unittest.TestCase):
    def setUp(self):
        self.events = [dict(ms=i) for i in range(1, 433)] + [dict(ms=2500)]
        self.frames = [dict(step=432, encoded_ms=435, presented_ms=470, callback_ms=471),
                       dict(step=433, encoded_ms=2505, presented_ms=2570, callback_ms=2572)]
        self.stops = [dict(step=432, ms=480, confirmed=1), dict(step=433, ms=2575, confirmed=1)]
        self.issues = []

    def grade(self, schedule="adaptive"):
        return verify["decisions"](self.frames, self.stops, self.events, schedule, self.issues)

    def test_previous_step_or_zero_callback_cannot_stop_next_step(self):
        self.frames[1]["presented_ms"] = 0
        with self.assertRaisesRegex(AssertionError, "stale"):
            self.grade()

    def test_timestamp_alone_cannot_stop_before_callback(self):
        self.frames[1]["callback_ms"] = 2577
        with self.assertRaisesRegex(AssertionError, "stale"):
            self.grade()

    def test_timeout_uses_first_encoding_not_dispatch(self):
        self.stops[1].update(ms=2620, confirmed=0)
        self.frames[1].pop("presented_ms")
        with self.assertRaisesRegex(AssertionError, "premature timeout"):
            self.grade()
        self.stops[1]["ms"] = 2625
        self.assertEqual(self.grade()["isolated"]["reason"], "timeout")
        self.assertIn("isolated no positive timestamp", self.issues)

    def test_timeout_control_keeps_real_callback_evidence(self):
        for stop, frame in zip(self.stops, self.frames):
            stop.update(ms=frame["encoded_ms"]+125, confirmed=0)
        result = self.grade("timeout")
        self.assertEqual(result["isolated"]["first_ms"], 70)
        self.assertEqual(self.issues, [])
        with self.assertRaisesRegex(AssertionError, "ignored confirmation"):
            self.grade()

    def test_submission_after_stop_is_recorded(self):
        self.frames.append(dict(step=433, encoded_ms=2590, presented_ms=2610, callback_ms=2611))
        self.grade()
        self.assertIn("submission after stop at 433", self.issues)

    def test_turn_and_return_are_independent(self):
        offsets = [0, 335, 336, 384, 384, 383, 336, 335]
        stamps = [-1, 340, 345, 390, 391, 400, 445, 2540]
        result = verify["movement"](offsets, stamps, self.events, self.issues, "metal")
        self.assertEqual(self.issues, [])
        self.assertEqual(result["positions"], 5)
        self.assertEqual(result["isolated_ms"], 40)
        self.assertEqual(set(range(1, 433))-set(result["missing"]), {335, 336, 384, 385, 432})

    def test_missed_peak_is_not_assigned_to_either_leg(self):
        result = verify["movement"]([0, 383, 336, 335], [-1, 390, 440, 2540],
                                    self.events, self.issues, "window")
        self.assertIsNone(result["missing"])
        self.assertIn("window missed turn", self.issues)


if __name__ == "__main__":
    unittest.main()
