"""Keep ordered wheel queue diagnostics independent of drawable occupancy."""
import json
import unittest

if __package__:
    from .ordered_repeats import ROOT, analyze
    from .presentation_trace import repeat_work, report
else:
    from ordered_repeats import ROOT, analyze
    from presentation_trace import repeat_work, report


def fixture(*draws):
    return dict(scale=2, end=5000,
                wheel_queued=[[i, i*10] for i in range(1, 145)],
                updates=[[i, i*10+2, True] for i in range(1, 145)],
                drawables=[dict(x=-2*i, encoded=t, presented=p, gpu_ms=.25) for i, t, p in draws])


class OrderedRepeats(unittest.TestCase):
    def test_distinct_first_presentations_cross_the_warmup_boundary(self):
        # A second drawable for 23 cannot inflate the count. A first display
        # exactly at enqueue is no longer waiting. A zero never reached display.
        counts, waiting, events = repeat_work(fixture((21, 213, 0), (22, 223, 250),
                                                  (23, 233, 254), (23, 241, 257),
                                                  (24, 243, 261), (25, 253, 265)))
        self.assertEqual(waiting, {"2": 2, "0": 118})
        self.assertEqual((counts["queued_duplicates"], counts["awaiting_first"]), (1, 1))
        self.assertEqual(events[0]["next_enqueue_ms"], 240)
        self.assertEqual(events[0]["next_handler_ms"], 242)

    def test_recovery_is_not_a_duplicate(self):
        counts, _, events = repeat_work(fixture((30, 303, 0), (30, 306, 0), (30, 311, 335),
                                             (31, 313, 360), (31, 317, 353)))
        self.assertEqual([e["kind"] for e in events], ["failed_retries", "recovered", "overtook"])
        self.assertEqual(events[-1]["first_presented_ms"], 353)
        self.assertEqual(counts["queued_duplicates"], 0)

    def test_endpoint_reserve_and_final_idle_are_separate(self):
        counts, _, events = repeat_work(fixture((144, 1443, 1460), (144, 1478, 1490),
                                             (144, 2344, 2367), (144, 4300, 4310)))
        self.assertEqual(counts["late_refreshes"], 1)
        self.assertEqual(counts["duplicates"], 2)
        self.assertFalse(any(e["next_queued"] for e in events))

    def test_long_hold_also_reserves_a_refresh_before_the_next_enqueue(self):
        trace = fixture((72, 723, 748), (72, 1624, 1650), (72, 1626, 1655))
        trace["wheel_queued"][72][1] = 1625
        counts, _, events = repeat_work(trace)
        self.assertEqual([e["kind"] for e in events], ["late_refreshes", "duplicates"])
        self.assertEqual(counts["queued_duplicates"], 1)

    def test_single_trace_includes_warmup_duplicates_and_stays_opt_in(self):
        path = ROOT / "evidence/performance/moving-rows/live/forward-1920-independent-60-before.json"
        trace = json.loads(path.read_text())
        self.assertNotIn("repeat_work", report(trace))
        result = report(trace, repeats=True)
        work = result["repeat_work"]
        self.assertEqual(sum(work["prior_pending_at_enqueue"].values()), 120)
        self.assertEqual(work["counts"]["queued_duplicates"], 1)
        self.assertEqual(result["steps"][0]["step"], 1)
        self.assertEqual(len(result["steps"][0]["attempts"]), 2)
        with self.assertRaises(ValueError):
            report(trace, step=1, repeats=True)

    def test_archived_flashback_remains_rejected(self):
        report = analyze(ROOT / "evidence/performance/moving-rows/rejected")
        self.assertEqual(report["status"], "rejected")
        name = "reverse-1920-independent-60-before.json"
        regression, = report["failures"][name]["regressions"]
        self.assertEqual(regression[1::2], [62, 61])
        window = report["windows"][name]
        self.assertFalse(window["order_valid"])
        duplicate, = [e for e in window["events"] if e["step"] == 61]
        self.assertTrue(duplicate["next_queued"])
        self.assertLess(duplicate["encoded_ms"], duplicate["first_presented_ms"])
