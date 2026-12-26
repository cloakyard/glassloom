"""Timing safeguards for the compact slider reversal inspection."""
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

scripts = Path(__file__).resolve().parent
with patch.object(sys, "path", [str(scripts), *sys.path]):
    audit = runpy.run_path(str(scripts / "verify-slider-turn.py"))


def trace(times, center, back):
    times = np.array(times, dtype=float)
    return SimpleNamespace(times=times, center=np.array(center, dtype=float),
                           events=dict(fast=[5], out=[40], back=np.array(back)),
                           index=lambda t: np.searchsorted(times, t, side="right") - 1)


class TurnTests(unittest.TestCase):
    def test_peak_is_distinct_from_first_visible_reverse_step(self):
        run = trace([0, 10, 20, 40, 50, 85, 113, 129, 135, 144, 163],
                    [60, 59, 50, -60, -50, 24, 35, 34.5, 32, 24, 12], [100, 120])
        result = audit["landmarks"](run)
        self.assertEqual(result["from_rest_ms"], 12.5)
        self.assertEqual(result["apex_ms"], 13)
        self.assertEqual(result["inward_ms"], 35)
        self.assertEqual(result["reverse_half_step_ms"], 43.5)
        self.assertEqual(result["observed"], 2)
        self.assertEqual(result["gap_ms"], 35)

    def test_no_inward_movement_cannot_count_as_an_early_turn(self):
        run = trace([0, 20, 50, 90, 110, 140, 220], [60, 50, -50, 21, 36, 36, 36], [100, 120])
        with self.assertRaisesRegex(ValueError, "No visible response"):
            audit["landmarks"](run)

    def test_intervals_use_presented_frames_and_equal_command_weight(self):
        ref = trace([0, 10, 20, 60], [10, 0, 20, -100], [0, 20, 60])
        other = trace([1, 8, 32, 50], [10, 0, 20, 100], [2, 14, 50])
        # First interval identical. Second differs by 20 for half the interval.
        self.assertEqual(audit["interval_error"](ref, other), 5)


if __name__ == "__main__":
    unittest.main()
