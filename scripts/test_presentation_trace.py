"""Regrade a real Metal restart, then vary clocks and submission outcomes offline."""
import json
from pathlib import Path
import unittest

if __package__:
    from .presentation_trace import dispatch_overlap, inspect, report
else:
    from presentation_trace import dispatch_overlap, inspect, report


METAL = Path(__file__).resolve().parents[1] / "evidence/performance/metal"
RESTART = METAL / "queue-timing/live/reverse-1920-travel-shared-120-2-restart.json"


class PresentationTrace(unittest.TestCase):
    def setUp(self):
        self.trace = json.loads(RESTART.read_text())
        self.rows = self.trace["drawables"]

    def test_missing_restart_surfaces_before_slowest_visible_steps(self):
        result = report(self.trace)
        self.assertEqual(result["warmup"]["shown"], 24)
        measured = result["measured"]
        self.assertEqual((measured["shown"], measured["missing"]), (119, [73]))
        self.assertEqual(measured["p95_ms"]["queue_to_screen"], 37.443)
        self.assertEqual(measured["p95_ms"]["dispatch"], .13)  # All 120 inputs.
        missed, *slow = result["steps"]
        self.assertEqual((missed["step"], missed["state"]), (73, "skipped"))
        self.assertNotIn("queue_to_screen_ms", missed)
        self.assertEqual(missed["attempts"], [self.rows[72]])
        self.assertEqual(report(self.trace, 73)["steps"], [missed])
        clocks = missed["first_attempt"]
        self.assertAlmostEqual(clocks["next_enqueue_after_completion_ms"], 5.321, places=3)
        self.assertAlmostEqual(clocks["receipt_after_next_enqueue_ms"], 19.539, places=3)
        self.assertAlmostEqual(clocks["receipt_after_next_gpu_ms"], 13.320, places=3)
        self.assertNotIn("first_attempt", report(self.trace, 144)["steps"][0])
        self.assertEqual(len(slow), 5)
        self.assertEqual(slow, sorted(slow, key=lambda f: -f["queue_to_screen_ms"]))

    def test_retry_and_unsubmitted_endpoint_have_distinct_states(self):
        # A retry of 73 is shown before 74. The endpoint is never submitted.
        skipped = self.rows[72]
        retry = dict(skipped, encoded=skipped["encoded"]+.1, presented=skipped["presented_callback"]-.2)
        self.rows.insert(73, retry)
        self.rows[:] = [r for r in self.rows if r["x"] != -144*self.trace["scale"]]
        result = report(self.trace, all_steps=True)
        self.assertEqual(len(result["steps"]), 144)
        frame = result["steps"][72]
        self.assertEqual(frame["attempts"], [skipped, retry])
        self.assertEqual((frame["submissions"], frame["skipped"]), (2, 1))
        self.assertAlmostEqual(frame["presentation_callback_lag_ms"], .2)
        self.assertEqual(frame["queue_to_screen_ms"], retry["presented"]-frame["enqueued"])
        self.assertEqual(result["measured"]["recovered"], [73])
        self.assertEqual(result["measured"]["missing"], [144])
        self.assertNotIn("receipt_after_next_gpu_ms", result["steps"][-2]["first_attempt"])
        self.assertAlmostEqual(frame["first_attempt"]["receipt_after_next_gpu_ms"], 13.320, places=3)
        self.assertEqual(result["steps"][-1]["state"], "unsubmitted")

    def test_intervening_presentations_count_a_repeat_across_gpu_end(self):
        # Position 28 first appears exactly at 30's GPU end. Only the later
        # repeat is inside the interval, even when its callback arrives first.
        prior, current = self.rows[27], self.rows[29]
        repeat = dict(prior, encoded=prior["encoded"]+.1)
        prior.update(presented=current["gpu_end"], presented_callback=current["presented"]+1)
        self.rows.insert(28, repeat)
        frame = inspect(self.trace)[29]
        self.assertEqual(frame["intervening_steps"], [28, 29])
        self.assertEqual(frame["repeat_presentations"], 1)
        self.assertEqual(frame["first_intervening_to_screen_ms"], current["presented"]-repeat["presented"])
        prior["presented"] = repeat["presented"]+.1
        earlier = inspect(self.trace)[27]
        self.assertEqual(earlier["state"], "shown")
        self.assertEqual(earlier["queue_to_screen_ms"], repeat["presented"]-earlier["enqueued"])

    def test_ambiguous_order_or_missing_callbacks_are_never_skips(self):
        for offset in (0, .1):
            self.rows[0]["presented"] = self.rows[1]["presented"] + offset
            with self.assertRaisesRegex(AssertionError, "tied or reversed"):
                inspect(self.trace)
        self.rows[0]["presented"] = 0
        del self.rows[72]["presented"]
        with self.assertRaisesRegex(AssertionError, "Incomplete Metal callbacks"):
            inspect(self.trace)

    def test_clocks_checked_in_warmup_and_on_skipped_drawables(self):
        for index in (0, 72):
            row = self.rows[index]
            for change in (dict(acquired=None), dict(acquired=row["encoded"]+1),
                           dict(scheduled_callback=row["encoded"]-1),
                           dict(completed_callback=row["gpu_end"]-.1),
                           dict(presented_callback=max(row["encoded"], row["presented"])-.1),
                           dict(presented_callback=self.trace["end"]+1)):
                self.rows[index] = dict(row, **change)
                with self.subTest(index=index, change=change), self.assertRaises(AssertionError):
                    inspect(self.trace)
            self.rows[index] = row

    def test_input_and_capture_identity(self):
        trace = self.trace
        wheels = trace["wheel_queued"]
        for change in (dict(restart_ms=None), dict(restart_ms=500), dict(metal_link={}),
                       dict(case=dict(trace["case"], hz=60.5)),
                       dict(layer=dict(trace["layer"], callbacks=1)),
                       dict(wheel_queued=wheels[:-1]+[wheels[-2]]),
                       dict(wheel_queued=[[1, trace["updates"][0][1]+1], *wheels[1:]]),
                       dict(drawables=list(reversed(self.rows)))):
            with self.subTest(field=next(iter(change))), self.assertRaises(AssertionError):
                inspect(dict(trace, **change))
        del trace["restart_ms"]
        with self.assertRaisesRegex(AssertionError, "restart metadata"):
            inspect(trace)

    def test_earlier_motion_study_does_not_invent_callback_lags(self):
        path = METAL / "plan/motion/live/forward-1920-independent-120-after.json"
        result = report(json.loads(path.read_text()), 144)
        self.assertEqual(result["measured"]["shown"], 120)
        self.assertNotIn("gpu_callback_lag", result["measured"]["p95_ms"])
        self.assertNotIn("presentation_callback_lag_ms", result["steps"][0])
        self.assertNotIn("first_attempt", report(json.loads(path.read_text()), 73)["steps"][0])

    def test_invalid_step_cannot_index_from_end(self):
        for step in (0, -1, 144.5, 145, True):
            with self.subTest(step=step), self.assertRaises(ValueError):
                report(self.trace, step)

    def test_dispatch_uses_previous_wait_and_includes_skips(self):
        # The missed first movement follows a 420 ms pause. Its own costly
        # draw cannot explain the time before dispatch.
        result = report(self.trace, dispatch=True)
        first, *slow = result["steps"]
        self.assertEqual((first["step"], first["state"]), (73, "skipped"))
        self.assertEqual(first["previous_draw"]["before_encode_ms"], 0)
        self.assertEqual(first["previous_draw"]["remaining_ms"], first["dispatch_ms"])
        self.assertEqual(result["measured_dispatch"]["inputs"], 120)
        self.assertEqual(len(slow), 5)
        self.assertEqual(slow, sorted(slow, key=lambda f: -f["dispatch_ms"]))
        with self.assertRaises(ValueError):
            report(self.trace, step=73, dispatch=True)

    def test_late_dispatch_is_bounded_without_acquisition_timestamps(self):
        path = METAL / "ordered-depth/forward-1920-shared-120-2-default.json"
        result = report(json.loads(path.read_text()), dispatch=True)
        summary = result["measured_dispatch"]
        self.assertEqual(summary["queued_before_previous_encode"], 120)
        self.assertEqual((summary["p95_ms"]["wait_min"], summary["p95_ms"]["wait_max"]),
                         (8.217, 8.226))
        step = result["steps"][0]
        self.assertEqual(step["step"], 34)
        previous = step["previous_draw"]
        self.assertAlmostEqual(previous["before_encode_ms"] + previous["remaining_ms"], step["dispatch_ms"])
        self.assertGreater(previous["wait_min_ms"], 14.59)
        self.assertLess(previous["wait_max_ms"], 14.6)
        self.assertLess(step["drawable_wait_ms"], 8)

    def test_overlap_bounds_contain_each_possible_wait_placement(self):
        for queued in range(1, 12):
            for wait in range(11):
                row = dict(encoded=10, drawable_wait_ms=wait)
                limits = dispatch_overlap(queued, 12, 0, row)
                samples = [max(0, end-max(queued, end-wait)) for end in range(wait, 11)]
                self.assertEqual(limits["wait_min_ms"], min(samples))
                self.assertEqual(limits["wait_max_ms"], max(samples))
                self.assertEqual(limits["before_encode_ms"] + limits["remaining_ms"], 12-queued)
                for end, overlap in enumerate(samples, start=wait):
                    hooked = dispatch_overlap(queued, 12, 0, dict(row, acquired=end))
                    self.assertLessEqual(hooked["wait_min_ms"], overlap)
                    self.assertEqual(hooked["wait_max_ms"], overlap)

    def test_preceding_retry_supplies_last_wait_and_never_adds_an_input(self):
        # A retry can overlap the next enqueue even after the original
        # draw was encoded. Fit that retry before the next handler.
        prior = self.rows[71]
        queued = self.trace["wheel_queued"][72][1]
        retry = dict(prior, acquired=queued+.01, encoded=queued+.02, drawable_wait_ms=.04,
                     gpu_start=queued+1, gpu_end=queued+2, gpu_ms=1, completed_callback=queued+3,
                     scheduled_callback=queued+.1, presented=0, presented_callback=queued+20)
        self.rows.insert(72, retry)
        result = report(self.trace, step=73)
        prior_bounds = result["steps"][0]["previous_draw"]
        self.assertAlmostEqual(prior_bounds["before_encode_ms"], .02)
        self.assertAlmostEqual(prior_bounds["wait_max_ms"], .01)
        self.assertEqual(result["measured_dispatch"]["inputs"], 120)
