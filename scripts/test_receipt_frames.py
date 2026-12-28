"""Check how the Metal study counts scheduler work separately from delivery."""
import unittest
from unittest.mock import patch

from receipt_frames import measure_handlers, verify
from test_animation_frames import trial


def sample():
    trace = trial()
    for row in trace["drawables"]:
        row["scheduler_receipt"] = False
    return trace


class ReceiptFrames(unittest.TestCase):
    def test_instrumentation_required_even_on_untracked_drawables(self):
        for value in (None, 0, 1, "true"):
            trace = sample()
            trace["drawables"][-1]["scheduler_receipt"] = value
            with self.subTest(value=value), self.assertRaisesRegex(AssertionError, "instrumentation"):
                measure_handlers(trace, 1920, "independent", 60)
        with self.assertRaisesRegex(AssertionError, "instrumentation"):
            measure_handlers(trial(), 1920, "independent", 60)

    def test_skipped_drawable_with_replacement_at_warmup_boundary(self):
        trace = sample()
        rows = trace["drawables"]
        for i in (24, 23):
            rows[i]["scheduler_receipt"] = True
            rows.insert(i, dict(rows[i], presented=0))
        report = measure_handlers(trace, 1920, "independent", 60)
        self.assertEqual((report["warmup_handlers"], report["measured_handlers"]), (2, 2))
        self.assertEqual((report["repeat_handlers"], report["tracked_positions"]), (2, 2))
        self.assertEqual(report["presented"], 120)

    @patch("receipt_frames.verify_runs")
    def test_reject_repeated_callbacks_and_extra_draws_in_either_order(self, grade):
        old = dict(build="before", target_hz=120, pixels_per_draw=16, tracked_positions=4,
                   warmup_handlers=3, measured_handlers=1, warmup_repeats=0, repeats=0)
        new = dict(old, build="after", tracked_positions=1, warmup_handlers=1, measured_handlers=0)
        for order in ([old, new], [new, old]):
            grade.return_value = dict(runs=order)
            verify(None)
            new["measured_handlers"] = 3
            with self.assertRaisesRegex(AssertionError, "callbacks"):
                verify(None)
            new["measured_handlers"] = 0
            new["repeats"] = 1
            with self.assertRaisesRegex(AssertionError, "submissions"):
                verify(None)
            new["repeats"] = 0
