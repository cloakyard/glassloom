"""Negative controls for the matched display capture study."""
import runpy
import unittest
from pathlib import Path

verify = runpy.run_path(str(Path(__file__).with_name("verify-button-display.py")))


class DisplayTest(unittest.TestCase):
    def change(self, positions, stamps, received):
        self.issues = []
        return verify["transition"](positions, stamps, received, 10, 2010, self.issues, "display")

    def test_late_buffer_and_early_delivery_have_independent_clocks(self):
        result = self.change([376, 375], [-200, 38], [-193, 33])
        self.assertEqual(result, dict(first_ms=28, arrival_ms=23))
        self.assertFalse(self.issues)
        self.change([376, 375], [-200, 38], [-193, 2020])
        self.assertIn("display delivered after observation", self.issues)

    def test_stale_target_cannot_count_as_motion(self):
        with self.assertRaisesRegex(AssertionError, "stale baseline"):
            self.change([375, 375], [-10, 30], [-5, 33])
        with self.assertRaisesRegex(AssertionError, "before input"):
            self.change([376, 375], [-10, 15], [-5, 9])

    def test_frozen_or_reverted_recording(self):
        result = self.change([376, 376, 375], [-10, 200, 2040], [-5, 205, 2042])
        self.assertIsNone(result["first_ms"])
        self.assertIn("display missing change", self.issues)
        self.change([376, 375, 376], [-10, 20, 25], [-5, 22, 26])
        self.assertIn("display returned to start", self.issues)

    def test_absent_callback_is_distinct_from_zero(self):
        frame = dict(step=1, image_x_px=-750, encoded_ms=5, completed=1, id=2)
        issues = []
        row = verify["metal"]([frame, dict(frame, id=3, encoded_ms=10, presented_ms=0)], 1, 2001, True, issues)
        self.assertEqual((row["pending"], row["skipped"]), (1, 1))
        self.assertIn("incomplete callbacks", issues)
        self.assertIn("no positive presentation timestamp", issues)

    def test_a_repeat_can_be_the_first_presentation(self):
        frame = dict(step=1, image_x_px=-750, encoded_ms=5, completed=1, id=2, presented_ms=0)
        issues = []
        row = verify["metal"]([frame, dict(frame, id=3, encoded_ms=10, presented_ms=24)], 1, 2001, False, issues)
        self.assertEqual((row["first_submission"], row["first_ms"]), (2, 23))
        self.assertEqual(issues, ["unexpected repeat"])

    def test_order_and_control_subtraction(self):
        for rate in (60, 120):
            trials = []
            for trial in range(4):
                paired = verify["dual"](rate, trial)
                value = trial*10 + (3 if paired else 0)
                trials.append(dict(paired=paired, window=dict(first_ms=value, arrival_ms=value+1),
                                   display=dict(first_ms=value+4, arrival_ms=value-1), metal=dict(first_ms=None)))
            result = verify["compare"](trials)
            self.assertEqual(result["window_shift_ms"], 3)
            self.assertEqual(result["display_minus_window_first_ms"], [4, 4])
            self.assertEqual(result["display_minus_window_arrival_ms"], [-2, -2])
            self.assertIsNone(result["metal_shift_ms"])


if __name__ == "__main__":
    unittest.main()
