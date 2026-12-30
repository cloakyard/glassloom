"""Offline checks of ordinary wheel delivery and the last visible Metal frame."""
import unittest
from unittest.mock import patch

from idle_frames import capture_run, measure, sequence, verify
from test_ordered_wheel import ordered


def trial(width=1920, mode="independent", hz=120):
    trace = ordered(width, mode, hz)
    del trace["layer"]
    return trace


def run(trace):
    return measure(trace, 1920, "independent", 120)


def paused(changes=None):
    trace = trial()
    gaps = {24: 125, 48: 250, 72: 500, 96: 750, 120: 1500}
    gaps.update(changes or {})
    for step, gap in gaps.items():
        delta = gap - (trace["wheel_queued"][step][1] - trace["updates"][step-1][1])
        for i in range(step, 144):
            trace["wheel_queued"][i][1] += delta
            trace["updates"][i][1] += delta
            for key in ("encoded", "gpu_start", "gpu_end", "presented"):
                trace["drawables"][i][key] += delta
        trace["end"] += delta
    return trace


def resumes(trace):
    return measure(trace, 1920, "independent", 120, resumes=True)


class IdleFrames(unittest.TestCase):
    def test_ordered_resumes_require_all_wakes_without_layer_callbacks(self):
        with patch("idle_frames.capture_case", return_value=trial()) as capture:
            capture_run("trace", "probe", 1920, "independent", 120, holds=True, ordered=True)
            capture.assert_called_once_with("trace", "probe", 1920, 24, "independent", 120,
                                            wheel=True, holds=True, layer="ordered")
        trace = paused()
        with self.assertRaisesRegex(AssertionError, "ordered input"):
            measure(trace, 1920, "independent", 120, resumes=True, ordered=True)
        trace["layer"] = ordered()["layer"]
        with self.assertRaisesRegex(AssertionError, "input hint"):
            resumes(trace)
        row = measure(trace, 1920, "independent", 120, resumes=True, ordered=True)
        self.assertEqual(row["resumes"][-1]["first_visible_step"], 121)
        for field, wrong in (("requests", 143), ("callbacks", 1), ("created", 1),
                             ("dropped", 1), ("live_start", 2), ("live_end", True)):
            with self.subTest(field=field), self.assertRaisesRegex(AssertionError, "ordered input"):
                sample = dict(trace, layer={**trace["layer"], field: wrong})
                measure(sample, 1920, "independent", 120, resumes=True, ordered=True)

    def test_resumes_exclude_idle_gaps_and_count_held_draws_before_enqueue(self):
        trace = paused({24: 123, 120: 1590})
        rows = trace["drawables"]
        # Count a warm-up repeat. Exclude a second one encoded just after
        # enqueue, even though the next handler has not run yet.
        t = trace["updates"][23][1]
        for index, offset in [(24, 85), (25, 123.5)]:
            rows.insert(index, dict(rows[23], encoded=t+offset, gpu_start=t+offset+1,
                                    gpu_end=t+offset+3, presented=0))
        row = resumes(trace)
        gaps = row["resumes"]
        self.assertEqual([g["actual_ms"] for g in gaps], [123, 250, 500, 750, 1590])
        self.assertEqual([g["requested_ms"] for g in gaps], [125, 250, 500, 750, 1500])
        self.assertEqual([g["first_visible_step"] for g in gaps], [25, 49, 73, 97, 121])
        self.assertEqual([g["first_visible_ms"] for g in gaps], [21]*5)
        self.assertEqual((gaps[0]["held_repeats"], gaps[0]["held_repeat_gpu_ms"]), (1, 2))
        self.assertEqual(row["repeated"], 0)
        for field in ("interval_p95_ms", "longest_interval_ms", "estimated_missed_slots",
                      "delivered_hz", "update_hz"):
            self.assertNotIn(field, row)
        with self.assertRaisesRegex(AssertionError, "--resumes"):
            run(trace)

    def test_resume_time_runs_from_first_enqueue_even_when_initial_updates_are_lost(self):
        trace = paused()
        rows = trace["drawables"]
        del rows[120:]
        rows[49]["presented"] = 0
        rows[71]["presented"] = 0
        del rows[48]
        data = resumes(trace)
        self.assertFalse(data["delivery_complete"] or data["within_budget"])
        gap = data["resumes"][1]
        self.assertEqual((gap["first_visible_step"], gap["first_visible_ms"]), (51, 37.667))
        self.assertEqual((gap["unsubmitted_steps"], gap["skipped_steps"]), ([49], [50, 72]))
        final = data["resumes"][-1]
        self.assertEqual(final["unsubmitted_steps"], list(range(121, 145)))
        self.assertIsNone(final["first_visible_step"])
        self.assertIsNone(final["first_visible_ms"])
        del rows[49]["presented"]
        gaps = resumes(trace)["resumes"]
        self.assertEqual(gaps[1]["unknown_steps"], [51])
        self.assertTrue(all(g["first_visible_ms"] is None for g in gaps))

    def test_pause_validation(self):
        for gaps in ({24: 122}, {120: 1591}, {30: 125}):
            with self.subTest(gaps=gaps), self.assertRaisesRegex(AssertionError, "pause"):
                resumes(paused(gaps))
        with self.assertRaisesRegex(AssertionError, "pause"):
            resumes(trial())

    def test_matrix_and_capture_request(self):
        cases = list(sequence())
        self.assertEqual(len(cases), 16)
        self.assertEqual(len({c[0] for c in cases}), 16)
        self.assertEqual([c[2:] for c in cases[:8]], [c[2:] for c in reversed(cases[8:])])
        self.assertEqual({c[2:] for c in cases},
                         {(w, m, hz, b) for w, m in ((1920, "independent"), (3840, "shared"))
                          for hz in (60, 120) for b in ("before", "after")})
        with patch("idle_frames.capture_case", return_value=trial()) as capture:
            for name, _, width, mode, hz, build in cases:
                capture_run(name, build, width, mode, hz)
                capture.assert_called_with(name, build, width, 24, mode, hz, wheel=True, holds=False, layer="0")
                row = measure(trial(width, mode, hz), width, mode, hz)
                self.assertTrue(row["delivery_complete"])
                self.assertFalse(row["within_budget"])
                self.assertEqual((row["submitted"], row["presented"], row["post_display_repeats"]),
                                 (120, 120, 0))
                self.assertEqual((row["queue_to_screen_p95_ms"], row["post_gpu_p95_ms"]), (21, 16))

    def test_retry_can_present_first_and_only_later_encodes_count_as_tail(self):
        trace = trial()
        rows = trace["drawables"]
        t = trace["updates"][-1][1]
        rows[-1]["presented"] = 0
        # First positive presentation is t+20. Include a submission exactly
        # at that instant, one strictly later and a skipped final repeat.
        for offset, displayed in [(6, 20), (20, 35), (30, 50), (80, 0)]:
            rows.append(dict(rows[-1], encoded=t+offset, gpu_start=t+offset+1,
                             gpu_end=t+offset+2, gpu_ms=1, presented=t+displayed if displayed else 0))
        row = run(trace)
        self.assertTrue(row["delivery_complete"])
        expected = dict(presented=120, submissions=124, repeated=4, endpoint_repeats=4, skipped=2,
                        total_gpu_ms=244, repeated_gpu_ms=4, post_display_repeats=2,
                        post_display_gpu_ms=2, last_encode_after_handler_ms=80)
        self.assertEqual({k: row[k] for k in expected}, expected)

    def test_missing_steps_and_endpoint_are_failures_even_when_fast(self):
        trace = trial()
        for row in trace["drawables"]:
            row["presented"] = row["encoded"] + 5
        self.assertTrue(run(trace)["within_budget"])
        del trace["drawables"][24]
        trace["drawables"][-1]["presented"] = 0
        row = run(trace)
        self.assertFalse(row["delivery_complete"] or row["within_budget"])
        self.assertEqual((row["unsubmitted"], row["unseen"], row["missing_updates"]), (1, 1, [25, 144]))
        self.assertEqual((row["queue_to_screen_p95_ms"], row["last_encode_after_handler_ms"]), (7, 1))
        self.assertIsNone(row["post_display_repeats"])
        self.assertIsNone(row["post_display_gpu_ms"])
        trace["drawables"].pop()
        self.assertIsNone(run(trace)["last_encode_after_handler_ms"])

    def test_unknown_order_keeps_work_but_omits_visible_timings(self):
        for error in ("tied", "regression", "missing", "warmup"):
            with self.subTest(error=error):
                trace = trial()
                rows = trace["drawables"]
                if error in ("tied", "regression"):
                    rows[24]["presented"] = rows[25]["presented"] + int(error == "regression")
                else:
                    del rows[0 if error == "warmup" else 54]["presented"]
                row = run(trace)
                self.assertFalse(row["order_valid"] or row["delivery_complete"] or row["within_budget"])
                self.assertEqual((row["submissions"], row["total_gpu_ms"], row["queue_to_handler_p95_ms"]),
                                 (120, 240, 1))
                for key in ("queue_to_screen_p95_ms", "post_display_gpu_ms", "latency_p95_ms", "presented"):
                    self.assertIsNone(row[key])

    def test_warmup_skip_and_absent_callback_are_separate(self):
        trace = trial()
        trace["drawables"][0]["presented"] = 0
        row = run(trace)
        self.assertFalse(row["full_delivery_complete"])
        self.assertTrue(row["delivery_complete"])
        self.assertEqual(row["warmup_skipped_updates"], [1])
        self.assertEqual(row["first_visible_step"], 2)
        del trace["drawables"][1]["presented"]
        row = run(trace)
        self.assertEqual(row["warmup_skipped_updates"], [1])
        self.assertEqual(row["all_missing_callbacks"], 1)
        self.assertIsNone(row["first_visible_step"])

    def test_capture_stops_at_the_first_inconsistent_window(self):
        trace = trial()
        trace["drawables"][-1].update(copies=14, copied_pixels=4580352)
        with patch("idle_frames.capture_case", return_value=trace), self.assertRaisesRegex(
                AssertionError, "14, 4580352"):
            capture_run("trace", "probe", 1920, "independent", 60)

    def test_probe_clock_and_workload_checks(self):
        for mutate in (lambda t: t.update(layer={}), lambda t: t.update(metal_link={}),
                       lambda t: t["drawables"][0].update(transaction=True),
                       lambda t: t["drawables"][0].update(link_tick=0),
                       lambda t: t["drawables"][0].update(limit=2),
                       lambda t: t["drawables"][0].update(confirmed_redraws=True),
                       lambda t: t["drawables"][0].update(copied_pixels=8192),
                       lambda t: t["drawables"].reverse(),
                       lambda t: t["wheel_queued"].reverse(),
                       lambda t: t["wheel_queued"][24].__setitem__(1, t["updates"][23][1]),
                       lambda t: t.update(end=t["end"]-500)):
            with self.subTest(mutate=mutate):
                trace = trial()
                mutate(trace)
                with self.assertRaises(AssertionError):
                    run(trace)

        rows = [dict(width=1920, mode="independent", pixels_per_draw=p) for p in (4096, 8192)]
        with patch("idle_frames.verify_runs", return_value=dict(runs=rows)):
            with self.assertRaisesRegex(AssertionError, "between builds"):
                verify(None)


if __name__ == "__main__":
    unittest.main()
