"""Timing checks for the adaptive study's two launch orders."""
import runpy
import unittest
from pathlib import Path

orders = runpy.run_path(str(Path(__file__).with_name("compare-adaptive-orders.py")))


class AdaptiveOrderTest(unittest.TestCase):
    def setUp(self):
        self.events = [dict(ms=s * 10, callback_ms=s * 10 - 0.25) for s in range(1, 434)]
        self.events[-1].update(ms=6400, callback_ms=6399)
        self.data = dict(events=self.events,
                         receipts=[dict(step=i, ms=e["ms"] + 0.1) for i, e in enumerate(self.events, 1)],
                         views=[dict(step=i) for i in range(1, 434) if i != 61],
                         drawables=[dict(step=i, presented_ms=0 if i == 70 else i * 10 + 20)
                                    for i in range(1, 434) if i != 61])
        self.row = dict(view=dict(missing=[61]), encoded=dict(missing=[61]), metal=dict(missing=[61, 70]))

    def test_separates_lost_view_and_skipped_drawable(self):
        self.events[61].update(ms=610.3, callback_ms=610.2)
        self.data["receipts"][61]["ms"] = 610.4
        result = orders["inspect_trial"](self.data, self.row)
        self.assertEqual(result["step_61"]["next_ms"], 0.3)
        self.assertEqual(result["step_61"]["prior_ms"], 10)
        self.assertEqual(result["missing"][0]["absent"], ["view", "encoded", "metal"])
        self.assertEqual(result["missing"][1]["absent"], ["metal"])
        self.assertEqual(result["under_4_ms"], dict(intervals=1, missed_views=1))
        self.assertEqual(result["at_least_4_ms"], dict(intervals=430, missed_views=0))

    def test_exactly_four_ms_belongs_to_longer_intervals(self):
        self.events[61].update(ms=614, callback_ms=613.75)
        self.data["receipts"][61]["ms"] = 614.1
        result = orders["inspect_trial"](self.data, self.row)
        self.assertEqual(result["under_4_ms"], dict(intervals=0, missed_views=0))
        self.assertEqual(result["at_least_4_ms"], dict(intervals=431, missed_views=1))

    def test_pause_does_not_inflate_interval_statistics(self):
        gaps = orders["intervals"](self.data)
        self.assertEqual(gaps, [10] * 431)
        self.assertIsNone(orders["timing"](self.data, gaps, 1)["prior_ms"])
        self.assertIsNone(orders["timing"](self.data, gaps, 432)["next_ms"])

    def test_rejects_mismatched_decode(self):
        self.row["view"]["missing"] = []
        with self.assertRaisesRegex(AssertionError, "view"):
            orders["inspect_trial"](self.data, self.row)

    def test_receipt_must_precede_next_dispatch(self):
        self.data["receipts"][60]["ms"] = self.events[61]["ms"]
        with self.assertRaises(AssertionError):
            orders["intervals"](self.data)


if __name__ == "__main__":
    unittest.main()
