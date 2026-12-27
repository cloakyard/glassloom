"""Synthetic frame records for the offline Metal layer reuse check."""
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


checker = runpy.run_path(str(Path(__file__).with_name("check-layer-reuse.py")))
measure, verify = checker["measure"], checker["verify"]


def fixture(hz=60, recreate=False):
    ticks = [(i, 1000*i/hz) for i in range(1, 145)]
    churn = 144 if recreate else 0
    return dict(
        case=dict(width=1920, count=24, mode="independent", hz=hz),
        appearance="NSAppearanceNameAqua", reduce_transparency=False, increase_contrast=False,
        os="fixture", scale=2, max_hz=120, gpu="fixture", driver="test", driver_build="0",
        screen_width=3000, screen_height=2000, key=True, end=ticks[-1][1]+2500,
        wheel_queued=[[i, t-1] for i, t in ticks], updates=[[i, t, True] for i, t in ticks],
        layer=dict(requests=144, callbacks=144, created=churn, dropped=churn, live_start=1, live_end=1),
        drawables=[dict(x=-2*i, width=1920, height=1080, lenses=24, copies=8, copied_pixels=4096,
                        limit=3, synchronized=True, transaction=True, confirmed_redraws=False,
                        encoded=t+1, drawable_wait_ms=.1, gpu_start=t+2, gpu_end=t+4, gpu_ms=2,
                        completed=True, presented=t+20) for i, t in ticks])


class LayerReuse(unittest.TestCase):
    def test_a_full_sequence_can_be_too_slow_at_either_stage(self):
        check = checker["require_rate"]
        runs = [dict(policy='reuse', **measure(fixture(hz), hz)) for hz in (60, 120)]
        check(dict(runs=runs), 95)
        for index in (0, 1):
            for key in ("delivered_hz", "update_hz"):
                with self.subTest(index=index, key=key):
                    trials = [dict(row) for row in runs]
                    trials[index][key] = 40.
                    with self.assertRaisesRegex(ValueError, key):
                        check(dict(runs=trials), 95)
        for value in (float("nan"), float("inf"), -10, 0, 101):
            with self.assertRaises(ValueError):
                check(dict(runs=runs), value)

    def test_counts_actual_callbacks_and_distinct_presentations(self):
        trace = fixture()
        trace["drawables"][48]["transaction"] = False
        trace["layer"]["callbacks"] -= 1
        rows = trace["drawables"]
        rows.insert(67, dict(rows[67], presented=0, transaction=False))
        result = measure(trace, 60)
        self.assertEqual((result["skipped"], result["presented"], result["transaction_scenes"]), (1, 120, 119))
        self.assertEqual((result["queue_to_screen_p95_ms"], result["over_budget"]), (21, 120))
        for recreate in (True, False):
            trace = fixture(120, recreate)
            measure(trace, 120, recreate=recreate)
            with self.assertRaisesRegex(AssertionError, "churn"):
                measure(trace, 120, recreate=not recreate)

    def test_link_counts_and_transactions_are_required(self):
        for invalid in (dict(requests=143), dict(callbacks=143), dict(created=1, dropped=1),
                        dict(live_end=0), dict(live_start=True), dict(dropped=None)):
            trace = fixture()
            trace["layer"].update(invalid)
            with self.subTest(invalid=invalid), self.assertRaises(AssertionError):
                measure(trace, 60)
        trace = fixture()
        for row in trace["drawables"]:
            row["transaction"] = False
        with self.assertRaisesRegex(AssertionError, "transaction"):
            measure(trace, 60)

    def test_missing_or_stale_frames_include_warmup_and_repeats(self):
        trace = fixture()
        rows = trace["drawables"]
        rows.insert(1, dict(rows[0], presented=600))
        with self.assertRaisesRegex(AssertionError, "Stale scene"):
            measure(trace, 60)
        del rows[1]["presented"]
        with self.assertRaisesRegex(AssertionError, "Missing presentation"):
            measure(trace, 60)
        rows.pop(1)
        rows[25]["presented"] = 0
        with self.assertRaisesRegex(AssertionError, "never reached"):
            measure(trace, 60)

    def test_wheel_timing_pacing_and_idle_are_checked(self):
        trace = fixture()
        rows = trace["drawables"]
        rows.append(dict(rows[-1], encoded=4000, gpu_start=4001, gpu_end=4003, presented=4004))
        with self.assertRaisesRegex(AssertionError, "idle"):
            measure(trace, 60)
        rows.pop()
        rows[0]["limit"] = 2
        with self.assertRaisesRegex(AssertionError, "triple buffering"):
            measure(trace, 60)
        rows[0]["limit"] = 3
        trace["wheel_queued"][10][1] = 0
        with self.assertRaisesRegex(AssertionError, "wheel timing"):
            measure(trace, 60)

    def test_pairing_preserves_environment_and_work(self):
        with TemporaryDirectory() as folder:
            def pair(recreate):
                paths = [Path(folder)/f"{recreate}-{hz}.json" for hz in (60, 120)]
                for path, hz in zip(paths, (60, 120)):
                    path.write_text(json.dumps(fixture(hz, recreate)))
                return paths

            before, after = pair(True), pair(False)
            self.assertEqual(len(verify(after, before)["runs"]), 4)
            self.assertEqual(len(verify(after)["runs"]), 2)
            with self.assertRaises(ValueError):
                verify(after[::-1])
            trace = fixture(120)
            after[1].write_text(json.dumps(dict(trace, gpu="different")))
            with self.assertRaisesRegex(AssertionError, "Environment"):
                verify(after, before)
            for row in trace["drawables"]:
                row["copied_pixels"] += 1
            after[1].write_text(json.dumps(trace))
            with self.assertRaisesRegex(AssertionError, "Backdrop work"):
                verify(after, before)

    def test_queued_reuse_needs_real_callbacks_without_transactions(self):
        trace = fixture()
        with self.assertRaisesRegex(AssertionError, "queued"):
            measure(trace, 60, queued=True)
        for row in trace["drawables"]:
            row["transaction"] = False
        self.assertEqual(measure(trace, 60, queued=True)["transaction_scenes"], 0)
        with self.assertRaisesRegex(AssertionError, "transaction"):
            measure(trace, 60)
        trace["layer"]["callbacks"] = 0
        with self.assertRaisesRegex(AssertionError, "No layer callbacks"):
            measure(trace, 60, queued=True)

    def test_ordered_wake_has_no_layer_callback_or_transaction(self):
        trace = fixture()
        with self.assertRaisesRegex(AssertionError, "queued"):
            measure(trace, 60, ordered=True)
        for row in trace["drawables"]:
            row["transaction"] = False
        with self.assertRaisesRegex(AssertionError, "AppKit callback"):
            measure(trace, 60, ordered=True)
        trace["layer"]["callbacks"] = 0
        self.assertEqual(measure(trace, 60, ordered=True)["presented"], 120)
        trace["layer"]["requests"] -= 1
        with self.assertRaisesRegex(AssertionError, "request rejected"):
            measure(trace, 60, ordered=True)

    def test_capture_alternates_launch_order_and_protects_existing_traces(self):
        capture = checker["capture"]
        with TemporaryDirectory() as tmp:
            before, after = [[Path(tmp)/f"{link}-{hz}.json" for hz in (60, 120)] for link in ("old", "new")]
            runs = []
            def save(path, binary, width, count, mode, hz, *, wheel, layer):
                runs.append((hz, layer))
                self.assertTrue(wheel)
                path.write_text(json.dumps(fixture(hz, layer == "recreate")))
            with patch.dict(capture.__globals__, {"capture_case": save, "print": lambda *_, **kw: None}):
                capture(after, before, Path(__file__), True)
                self.assertEqual(runs, [(60, "1"), (60, "recreate"), (120, "recreate"), (120, "1")])
                self.assertEqual(len(verify(after, before)["runs"]), 4)
                with self.assertRaises(ValueError):
                    capture(after, before, Path(__file__), False)

    def test_recorded_result_is_bound_to_the_input_files(self):
        with TemporaryDirectory() as folder:
            paths = [Path(folder)/f"{hz}.json" for hz in (60, 120)]
            for path, hz in zip(paths, (60, 120)):
                path.write_text(json.dumps(fixture(hz)))
            report = Path(folder)/"results.json"
            args = ["check-layer-reuse.py", *map(str, paths)]
            with patch("sys.argv", [*args, "--output", str(report)]):
                checker["main"]()
            with patch("sys.argv", [*args, "--check-recorded", str(report)]):
                checker["main"]()
                paths[0].write_text(json.dumps(fixture(), indent=2))
                with self.assertRaisesRegex(AssertionError, "Recorded"):
                    checker["main"]()
