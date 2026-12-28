"""Exercise the ordered depth grader offline without allocating a drawable."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from frame_study import check_pacing, grade
from ordered_depth import cadence_sequence, capture, fixed_sequence, measure, sequence, startup_sequence, verify
from test_ordered_wheel import ordered


def trial(width=1920, mode="independent", hz=120, limit=2, policy="default"):
    trace = ordered(width, mode, hz)
    for row in trace["drawables"]:
        row.update(limit=limit, policy=policy, transaction=policy in ("transaction", "flush"))
    return trace


def run(trace):
    return measure(trace, 1920, "independent", 120, 2)


def cadence_trial(width=1920, mode="independent", hz=60, policy="pause"):
    trace = trial(width, mode, hz, 3, policy)
    trace.update(delay_ms=50 if policy == "default" else 1200, pre_input=2)
    return trace


def cadence_run(trace):
    case = trace["case"]
    return measure(trace, case["width"], case["mode"], case["hz"], 3,
                   trace["drawables"][0]["policy"], cadence=True)


class OrderedDepth(unittest.TestCase):
    def test_fixed_detects_a_slow_source_with_complete_delivery(self):
        trace = ordered()
        # One missed producer tick slows both endpoints, even with all callbacks.
        for i in range(72, 144):
            step, stamp, active = trace["updates"][i]
            trace["updates"][i] = step, stamp+10, active
            trace["wheel_queued"][i][1] += 10
            for key in ("encoded", "gpu_start", "gpu_end", "presented"):
                trace["drawables"][i][key] += 10
        trace["end"] += 10
        args = trace, 1920, "independent", 120, 3
        report = measure(*args, fixed=True)
        self.assertTrue(report["full_delivery_complete"])
        self.assertEqual(report["long_enqueue_gaps"], 1)
        self.assertLess(report["enqueue_hz"], 119)
        self.assertEqual(report["visible_span_ms"], report["enqueue_span_ms"])
        trace["drawables"][73]["presented"] = 0
        report = measure(*args, fixed=True)
        self.assertIsNone(report["visible_span_ms"])
        self.assertIsNone(report["delivered_hz"])
        self.assertEqual(report["missing_updates"], [74])
        trace["drawables"][0]["policy"] = "default"
        with self.assertRaises(AssertionError):
            measure(*args, fixed=True)

    def test_fixed_depth_uses_one_unmodified_probe_in_both_orders(self):
        cases = list(fixed_sequence())
        self.assertEqual(len({c[0] for c in cases}), 32)
        self.assertEqual([c[2:] for c in cases[:16]], [c[2:] for c in reversed(cases[16:])])

        def probe(command, *, env, check, timeout):
            _, _, path, width, count, mode, hz = command
            trace = ordered(int(width), mode, int(hz))
            del trace["case"]
            for row in trace["drawables"]:
                row["limit"] = int(env["GLASS_FRAME_DRAWABLES"])
            trace["drawables"][0]["presented"] = 0
            path.write_text(json.dumps(trace))

        with TemporaryDirectory() as temp:
            root = Path(temp)/"fixed"
            with patch("frame_study.subprocess.run", probe), patch("builtins.print"):
                capture(root, Path(__file__), fixed=True)
            report = verify(root, fixed=True)
            self.assertEqual(report["failures"]["warmup_missing"], 32)
            self.assertEqual(report["failures"]["incomplete_runs"], 0)
            for row in report["runs"]:
                self.assertEqual(row["enqueue_hz"], row["target_hz"])
                self.assertEqual(row["enqueue_gap_p95_ms"], round(1000/row["target_hz"], 3))
                self.assertEqual(row["visible_span_ms"], round(119000/row["target_hz"], 6))

    def test_cadence_paired_capture(self):
        cases = list(cadence_sequence())
        self.assertEqual(len({c[0] for c in cases}), 24)
        self.assertEqual([c[2:] for c in cases[:12]], [c[2:] for c in reversed(cases[12:])])
        self.assertEqual({c[2:] for c in cases},
                         {(w, m, hz, 3, p) for w, m in ((1920, "independent"), (3840, "shared"))
                          for hz in (60, 120) for p in ("default", "pause", "spacing", "phase")
                          if hz == 60 or p in ("default", "pause")})

        def probe(command, *, env, check, timeout):
            _, _, path, width, count, mode, hz = command
            self.assertEqual(env["GLASS_FRAME_DRAWABLES"], "3")
            trace = cadence_trial(int(width), mode, int(hz), env["GLASS_EXP_PRESENT"])
            if env["GLASS_EXP_PRESENT"] == "pause":
                trace["drawables"][1]["presented"] = 0
                del trace["drawables"][2]
            del trace["case"]
            path.write_text(json.dumps(trace))

        with TemporaryDirectory() as temp:
            root = Path(temp)/"paired"
            with patch("ordered_depth.subprocess.run", probe), patch("builtins.print"):
                capture(root, Path(__file__), cadence=True)
            report = verify(root, cadence=True)
            self.assertEqual(len(report["runs"]), 24)
            self.assertEqual(report["failures"], dict(incomplete_runs=0, missing_updates=0, ties=0,
                             regressions=0, full_incomplete_runs=8, warmup_missing=16,
                             warmup_skipped=8, warmup_unsubmitted=8, warmup_skipped_drawables=8))
            for r in report["runs"]:
                self.assertEqual(r["gap_error_p95_ms"], 0)
                self.assertEqual(r["full_delivery_complete"], r["policy"] != "pause")
                self.assertEqual(r["first_queue_to_screen_ms"], 21)
                self.assertEqual((r["first_visible_step"], r["first_queue_to_first_visible_ms"]), (1, 21))
                self.assertEqual(r.get("nominal_gaps"), 119 if r["target_hz"] == 60 else None)

    def test_cadence_skipped_repeats_and_unsubmitted_warmup_steps(self):
        trace = cadence_trial()
        rows = trace["drawables"]
        rows[0]["presented"] = 0
        del rows[1]
        rows.insert(0, dict(rows[0]))  # Both submissions skipped for step 1.
        rows.insert(2, dict(rows[2], presented=0))  # Only the repeat presented step 3.
        r = cadence_run(trace)
        self.assertTrue(r["delivery_complete"])
        self.assertFalse(r["full_delivery_complete"])
        self.assertEqual((r["warmup_unsubmitted"], r["warmup_unsubmitted_updates"]), (1, [2]))
        self.assertEqual((r["warmup_skipped"], r["warmup_skipped_updates"]), (1, [1]))
        self.assertEqual((r["warmup_missing"], r["warmup_missing_updates"]), (2, [1, 2]))
        self.assertEqual(r["warmup_skipped_drawables"], 3)
        self.assertIsNone(r["first_queue_to_screen_ms"])
        self.assertEqual((r["first_visible_step"], r["first_queue_to_first_visible_ms"]), (3, 54.333))

    def test_cadence_missing_entire_warmup_or_entire_run(self):
        trace = cadence_trial()
        del trace["drawables"][:24]
        r = cadence_run(trace)
        self.assertEqual(r["warmup_unsubmitted_updates"], list(range(1, 25)))
        self.assertEqual((r["first_visible_step"], r["first_queue_to_first_visible_ms"]), (25, 421))
        for row in trace["drawables"]:
            row["presented"] = 0
        r = cadence_run(trace)
        self.assertFalse(r["full_delivery_complete"])
        self.assertIsNone(r["first_visible_step"])
        self.assertIsNone(r["first_queue_to_first_visible_ms"])

    def test_cadence_rejects_mixed_conditions(self):
        for policy in ("default", "pause", "spacing", "phase"):
            trace = cadence_trial(policy=policy)
            for invalid in (0, 1000, True, None, float("inf"), float("nan"), 1234 if policy == "default" else 50):
                with self.subTest(policy=policy, delay=invalid), self.assertRaises(AssertionError):
                    cadence_run(dict(trace, delay_ms=invalid))
            with self.assertRaises(AssertionError):
                cadence_run(dict(trace, pre_input=True))
            trace["drawables"][-1]["synchronized"] = False
            with self.assertRaises(AssertionError):
                cadence_run(trace)
        for trace in (cadence_trial(hz=120, policy="phase"), cadence_trial(mode="shared"),
                      cadence_trial(policy="startup"), dict(cadence_trial(), max_hz=144)):
            with self.assertRaises(AssertionError):
                cadence_run(trace)

    def test_cadence_counts_both_neighbors_once_and_preserves_drops(self):
        trace = cadence_trial()
        rows = trace["drawables"]
        # The first 8 intervals alternate long/short. Include a repeat
        # of the first measured scene, then drop one unrelated submission.
        for i in (25, 27, 29, 31):
            rows[i]["presented"] += 1000/120
        rows[70]["presented"] = 0
        rows[0]["presented"] = 0
        rows.insert(25, dict(rows[24], presented=rows[24]["presented"]+1))
        r = cadence_run(trace)
        self.assertEqual((r["short_gaps"], r["nominal_gaps"], r["long_gaps"]), (4, 109, 5))
        self.assertEqual((r["long_with_short_neighbor"], r["gap_error_p95_ms"]), (4, 8.333))
        self.assertEqual((r["missing_updates"], r["skipped"], r["repeated"]), ([71], 1, 1))
        self.assertIsNone(r["first_queue_to_screen_ms"])
        self.assertFalse(r["delivery_complete"])
        rows[23]["presented"] = rows[24]["presented"]
        r = cadence_run(trace)
        self.assertFalse(r["full_delivery_complete"])
        self.assertIsNone(r["first_visible_step"])
        self.assertIsNone(r["first_queue_to_first_visible_ms"])
        for field in ("gap_error_p95_ms", "short_gaps", "nominal_gaps", "long_gaps", "long_with_short_neighbor"):
            self.assertIsNone(r[field])

    def test_distinct_clocks_and_first_visible_repeat(self):
        trace = trial()
        rows = trace["drawables"]
        for i in range(24):
            rows[i]["presented"] = trace["updates"][i][1]+7
        for index in range(143, 23, -1):
            t = trace["updates"][index][1]
            rows[index]["presented"] = 0
            rows.insert(index+1, dict(rows[index], encoded=t+3, drawable_wait_ms=.75,
                                     gpu_start=t+4, gpu_end=t+5, gpu_ms=1, presented=t+7))
        result = run(trace)
        self.assertTrue(result["delivery_complete"] and result["within_budget"])
        expected = dict(presented=120, repeated=120, endpoint_repeats=1, skipped=120,
                        total_gpu_ms=360, repeated_gpu_ms=120, queue_to_handler_p95_ms=1,
                        queue_to_screen_p95_ms=8, latency_p95_ms=7, update_to_encode_p95_ms=3,
                        drawable_wait_p95_ms=.75, encoded_to_gpu_p95_ms=1, first_gpu_p95_ms=1, post_gpu_p95_ms=2)
        self.assertEqual({k: result[k] for k in expected}, expected)

    def test_dropped_submissions_and_endpoint_are_measured_failures(self):
        trace = trial()
        for i in range(1, 145):
            trace["drawables"][i-1]["presented"] = trace["updates"][i-1][1]+6
        for i in range(136, 145):
            trace["drawables"][i-1]["presented"] = 0
            trace["wheel_queued"][i-1][1] -= 3
        del trace["drawables"][26]
        result = run(trace)
        self.assertEqual((result["skipped"], result["unseen"], result["unsubmitted"]), (9, 9, 1))
        self.assertEqual(result["missing_updates"], [27, *range(136, 145)])
        self.assertEqual((result["presented"], result["last_presented"]), (110, 135))
        self.assertEqual((result["queue_to_handler_p95_ms"], result["queue_to_screen_p95_ms"]), (4, 7))
        self.assertFalse(result["delivery_complete"] or result["within_budget"])
        with self.assertRaises(AssertionError):
            grade(trace, 1920, 24, "independent", 120, wheel=True)
        with self.assertRaises(AssertionError):
            check_pacing(trace, "standard")

    def test_no_measured_presentations_or_only_one(self):
        trace = trial()
        for row in trace["drawables"]:
            row["presented"] = 0
        empty = run(trace)
        self.assertEqual((empty["presented"], empty["skipped"], empty["gpu_p95_ms"]), (0, 120, 2))
        for name in ("last_presented", "delivered_hz", "queue_to_screen_p95_ms", "latency_p95_ms",
                     "interval_p95_ms", "post_gpu_p95_ms", "estimated_missed_slots"):
            self.assertIsNone(empty[name])
        trace["drawables"][-1]["presented"] = trace["updates"][-1][1]+10
        single = run(trace)
        self.assertIsNone(single["delivered_hz"])
        self.assertEqual((single["presented"], single["latency_p95_ms"]), (1, 10))

    def test_distinct_ties_and_flashbacks_invalidate_all_display_metrics(self):
        trace = trial()
        rows = trace["drawables"]
        rows[23]["presented"] = rows[24]["presented"]
        rows[47]["presented"] = rows[48]["presented"]+1
        result = run(trace)
        self.assertEqual(result["ties"], [[rows[24]["presented"], 24, 25]])
        self.assertEqual(result["regressions"], [[rows[48]["presented"], 49, rows[47]["presented"], 48]])
        self.assertFalse(result["order_valid"] or result["delivery_complete"] or result["within_budget"])
        self.assertEqual((result["timed_updates"], result["queue_to_handler_p95_ms"]), (120, 1))
        for name in ("presented", "last_presented", "post_gpu_p95_ms", "queue_to_screen_p95_ms",
                     "delivered_hz", "latency_p95_ms", "drawable_wait_p95_ms", "over_budget"):
            self.assertIsNone(result[name])
        with self.assertRaises(AssertionError):
            grade(trace, 1920, 24, "independent", 120, wheel=True)

    def test_invalid_clocks_or_missing_receipts_still_fail_including_warmup(self):
        for value in (-1, None, float("nan"), True):
            with self.subTest(value=value), self.assertRaises(AssertionError):
                trace = trial()
                trace["drawables"][0]["presented"] = value
                run(trace)
        for key in ("presented", "policy", "gpu_start", "transaction", "limit", "drawable_wait_ms"):
            with self.subTest(key=key), self.assertRaises(AssertionError):
                trace = trial()
                del trace["drawables"][1][key]
                run(trace)
        for key in ("wheel_queued", "drawables", "updates"):
            with self.subTest(key=key), self.assertRaises(AssertionError):
                trace = trial()
                trace[key][45:47] = reversed(trace[key][45:47])
                run(trace)

    def test_submission_identity_even_if_skipped_and_work_must_remain_fixed(self):
        for invalid in (dict(limit=3), dict(policy="timed"), dict(transaction=True), dict(synchronized=False),
                        dict(confirmed_redraws=True), dict(copied_pixels=2048), dict(drawable_wait_ms=2),
                        dict(x=-2, presented=0), dict(link_tick=1)):
            with self.subTest(invalid=invalid), self.assertRaises(AssertionError):
                trace = trial()
                trace["drawables"][-1].update(invalid)
                run(trace)
        trace = trial()
        trace["layer"]["callbacks"] = 1
        with self.assertRaises(AssertionError):
            run(trace)
        for policy in ("transaction", "flush", "scheduled", "timed", "bogus"):
            with self.subTest(policy=policy), self.assertRaises(AssertionError):
                trace = trial(policy=policy)
                for row in trace["drawables"]:
                    row["transaction"] = policy in ("scheduled", "timed")
                measure(trace, 1920, "independent", 120, 2, policy)

    def test_startup_and_sync_measurements_cannot_mix(self):
        cases = list(startup_sequence())
        self.assertEqual(len(set(cases)), 40)
        self.assertEqual([r[2:] for r in cases[:20]], [r[2:] for r in reversed(cases[20:])])
        for _, _, width, mode, hz, limit, policy in cases[:20]:
            with self.subTest(width=width, mode=mode, hz=hz, limit=limit, policy=policy):
                trace = trial(width, mode, hz, limit, policy)
                trace["pre_input"] = 4
                for row in trace["drawables"]:
                    row["synchronized"] = policy != "unsynced"
                args = (trace, width, mode, hz, limit, policy)
                report = measure(*args, startup=True)
                self.assertEqual(report["pre_input"], 4)
                self.assertEqual(report["first_dispatch_ms"], 1)
                if policy != "default":
                    with self.assertRaises(AssertionError):
                        measure(*args)
                trace["drawables"][0]["synchronized"] = policy == "unsynced"
                with self.assertRaises(AssertionError):
                    measure(*args, startup=True)
                trace["drawables"][0]["synchronized"] = policy != "unsynced"
                trace["pre_input"] = True
                with self.assertRaises(AssertionError):
                    measure(*args, startup=True)

    def test_reversed_matrix_capture_tracks_probe_and_files(self):
        cases = list(sequence())
        self.assertEqual(len({name for name, *_ in cases}), 48)
        self.assertEqual([c[2:] for c in cases[:24]], [c[2:] for c in reversed(cases[24:])])

        def probe(command, *, env, check, timeout):
            _, _, path, width, count, mode, hz = command
            self.assertEqual(count, "24")
            self.assertEqual(env["GLASS_FRAME_LAYER"], "ordered")
            trace = trial(int(width), mode, int(hz), int(env["GLASS_FRAME_DRAWABLES"]), env["GLASS_EXP_PRESENT"])
            del trace["case"]
            if "flush" in path.name and hz == "120":
                rows = trace["drawables"]
                rows[23]["presented"] = rows[24]["presented"]
            path.write_text(json.dumps(trace))

        with TemporaryDirectory() as temp:
            root = Path(temp)/"trial"
            with patch("ordered_depth.subprocess.run", probe), patch("builtins.print"):
                capture(root, Path(__file__))
            report = verify(root)
            self.assertEqual(len(report["runs"]), 48)
            self.assertEqual(report["failures"], dict(incomplete_runs=2, missing_updates=0, ties=2, regressions=0))
            path = root/cases[0][0]
            path.write_text(path.read_text()+" ")
            with self.assertRaises(AssertionError):
                verify(root)


if __name__ == "__main__":
    unittest.main()
