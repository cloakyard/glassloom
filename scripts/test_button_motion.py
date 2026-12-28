"""Registration, timing and signed RGB differences in the button sweep."""
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
with patch.object(sys, "path", [str(HERE), *sys.path]):
    motion = runpy.run_path(str(HERE / "verify-button-motion.py"))


class MovingButton(unittest.TestCase):
    def test_first_arrival_ignores_duplicates_and_restarts(self):
        offsets = np.array([0, 0, 1, 1, 3, 384, 384, 2, 4])
        first = motion["arrivals"](offsets, np.arange(len(offsets)), 7)
        self.assertEqual(first, {1: 2, 3: 4, 384: 5})

    def test_reject_reverse_or_incomplete_motion(self):
        for offsets in ([0, 2, 1, 384], [1, 2, 3, 384], [0, 1, 2, 3]):
            with self.assertRaises(AssertionError):
                motion["arrivals"](np.array(offsets, dtype=np.uint16), [1, 2, 3, 4], 5)

    def test_reject_ambiguous_clocks(self):
        for times in ([0, 1, 1], [1, 3, 2], [0, 1, np.nan]):
            with self.assertRaises(AssertionError):
                motion["arrivals"](np.array([0, 1, 384]), times, 5)
        with self.assertRaises(AssertionError):
            motion["timing"]([4, 6], [{"ms": 5}, {"ms": 6}], {1: 0, 2: 1}, 60)

    def test_missed_positions_leave_full_elapsed_gap(self):
        events = [{"ms": ms} for ms in (0, 8, 16, 24, 32)]
        result = motion["timing"]([2, 9, 18, 35, 43], events, {1: 0, 4: 3, 5: 4}, 60)
        self.assertEqual(result, dict(visible=3, latency_p95_ms=11, gap_p95_ms=33,
                                      longest_gap_ms=33, gaps_over_1_5_periods=1))

    def test_first_presentation_ignores_skips_repeats_and_callback_arrival(self):
        def frame(step, start, end, stamp):
            return dict(step=step, encoded_ms=start, gpu_end_ms=end, presented_ms=stamp,
                        callback_ms=stamp+12)
        events = [{"ms": 1}, {"ms": 5}]
        frames = [frame(1, 2, 4, 0), frame(1, 6, 8, 13), frame(1, 3, 4, 10),
                  frame(2, 6, 11, 12), frame(385, 101, 102, 200)]
        self.assertEqual(motion["presentation"](events, frames),
                         dict(displayed=2, event_to_encode_p95_ms=2, encode_to_gpu_end_p95_ms=5,
                              gpu_end_to_present_p95_ms=6, event_to_present_p95_ms=9,
                              majority_after_gpu=1))
        with self.assertRaises(AssertionError):
            motion["presentation"](events, [frame(1, 2, 9, 7)])

    def test_change_uses_signed_residuals_only_for_adjacent_positions(self):
        native = np.zeros((3, 80, 224, 3), dtype=np.uint8)
        native[1] = 50
        glass = np.zeros_like(native)
        glass[0], glass[1], glass[2] = 3, 47, 255
        face = (abs(motion["X"]) < 20) & (abs(motion["Y"]) < 10)
        result = motion["optics"](native, glass, [1, 2, 4], face)
        self.assertEqual(result["adjacent"], 1)
        self.assertEqual(result["rim"]["pixels"],
                         sum(result[region]["pixels"] for region in ("top", "bottom", "ends")))
        for region in ("face", "rim", "shadow"):
            self.assertEqual(result[region]["mean"], 87)
            self.assertEqual(result[region]["signed"], 85)
            self.assertEqual(result[region]["change"], 6)
            self.assertEqual(result[region]["change_p95"], 6)
