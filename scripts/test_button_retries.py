"""Separate actual recovery from unnecessary copies of the same input."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, "path", [str(Path(__file__).resolve().parent), *sys.path]):
    from compare_button_retries import retries


def drawable(step, encoded, stamp, callback):
    return dict(step=step, encoded_ms=encoded, presented_ms=stamp,
                callback_ms=callback, completed=1, transaction=0)


class RetryCounts(unittest.TestCase):
    def setUp(self):
        self.data = dict(events=[dict(ms=0)] * 401, drawables=[
            drawable(i, 3, 20, 21) for i in range(384, 402)
        ])

    def test_skips_and_new_submissions_are_distinct(self):
        frames = self.data["drawables"]
        frames[1:3] = [
            drawable(385, 3, 0, 9),  # Missing intermediate.
            drawable(386, 2, 0, 10),
            drawable(386, 28, 55, 58),
            drawable(386, 56, 65, 66),  # Displayed, but as yet unconfirmed.
            drawable(386, 905, 929, 930),  # Intentional late refresh.
        ]
        counts, delays = retries(self.data)
        self.assertEqual(counts, dict(submissions=20, skipped_first=2, missing=1,
                                      retried=1, first_retry_presented=1,
                                      late_refreshes=1, awaiting_success=1))
        self.assertEqual(delays, [28])

    def test_count_only_after_the_successful_retry(self):
        self.data["drawables"][1:2] = [
            drawable(385, 2, 0, 9), drawable(385, 30, 0, 40), drawable(385, 45, 66, 67),
        ]
        counts, delays = retries(self.data)
        self.assertEqual(counts["first_retry_presented"], 0)
        self.assertEqual(counts["awaiting_success"], 0)
        self.assertEqual(counts["missing"], 0)
        self.assertEqual(delays, [30])

    def test_reject_missing_step_and_work_beyond_the_idle_budget(self):
        frames = self.data["drawables"]
        frames.pop()
        with self.assertRaises(AssertionError):
            retries(self.data)
        frames.append(drawable(401, 1000, 1020, 1022))
        with self.assertRaises(AssertionError):
            retries(self.data)
