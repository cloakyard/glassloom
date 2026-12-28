"""Regrade a real Metal restart, then vary clocks and submission outcomes offline."""
import json
from pathlib import Path
import unittest

if __package__:
    from .presentation_trace import inspect, report
else:
    from presentation_trace import inspect, report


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

    def test_invalid_step_cannot_index_from_end(self):
        for step in (0, -1, 144.5, 145, True):
            with self.subTest(step=step), self.assertRaises(ValueError):
                report(self.trace, step)
