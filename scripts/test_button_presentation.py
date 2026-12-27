"""Negative controls for the sustained Metal verifier. Run with the measurement Python."""
import json
import runpy
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

from button_scroll_metrics import X, Y, reference
from toolbar_metrics import indexed_recordings, recorded_frames

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "evidence/interaction/button/scroll/sustained/light"
VERIFY = runpy.run_path(str(ROOT / "scripts/verify-button-presentation.py"))
VERIFY["APPS"].update(deferred="deferred", updates="updates", queued="queued")


class OrderedPulseTest(unittest.TestCase):
    def test_retry_and_late_callbacks_do_not_invert_the_display(self):
        rows = [dict(transaction=0, step=step, presented_ms=ms)
                for step, ms in [(384, 0), (384, 20), (384, 20), (385, 41), (385, 40)]]
        issues = []
        VERIFY["check_ordered_pulses"](rows, issues)
        self.assertEqual(issues, [])

    def test_mixed_paths_tied_steps_and_missing_times_do_not_pass(self):
        for bad in ({"transaction": 1}, {"presented_ms": 15}, {"presented_ms": 20},
                    {"presented_ms": None}, {"presented_ms": -1}, {"presented_ms": float("nan")}):
            with self.subTest(bad=bad):
                first = dict(transaction=0, step=384, presented_ms=20)
                second = dict(transaction=0, step=385, presented_ms=41)
                second.update(bad)
                issues = []
                VERIFY["check_ordered_pulses"]([first, second], issues)
                self.assertTrue(issues)


class PresentationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chart = reference("stripes")

    def test_queued_requires_a_layer_request_and_no_transaction_draws(self):
        source = STUDY.parents[1] / "queued/reverse/light/queued/brick-1"
        chart = reference("brick")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "brick-1"
            shutil.copytree(source, path)
            timeline = path / "timeline.json"
            data = json.loads(timeline.read_text())
            report, _ = VERIFY["measure"](path, "light", "queued", chart, display=True)
            self.assertEqual(report["outside"], [])
            self.assertEqual(report["metal_missing"], [])
            data["drawables"][0]["transaction"] = 1
            timeline.write_text(json.dumps(data))
            with self.assertRaisesRegex(AssertionError, "unexpected transaction"):
                VERIFY["measure"](path, "light", "queued", chart, display=True)
            data["drawables"][0]["transaction"] = 0
            del data["receipts"][0]["layer_us"]
            timeline.write_text(json.dumps(data))
            with self.assertRaisesRegex(AssertionError, "missing layer request"):
                VERIFY["measure"](path, "light", "queued", chart, display=True)

    def test_display_reversal_survives_a_correct_final_still(self):
        source = STUDY.parents[1] / "paired/brick/dark/layer/brick-1"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "brick-1"
            shutil.copytree(source, path)
            chart = reference("brick")
            data = json.loads((path / "timeline.json").read_text())
            folder = path / "display"
            frames = recorded_frames(folder, len(data["display_ms"]), compact=True, dimensions=(224, 80))
            offsets, _ = VERIFY["positions_for"](frames, chart, folder)
            ids = np.fromfile(folder / "frame-index.bin", "<u2")
            # Replace one repeated return frame with its predecessor's pixels.
            index = next(i for i in range(offsets.argmax()+1, len(ids)-2)
                         if offsets[i-1] > offsets[i] == offsets[i+1] and offsets[i] > 0)
            ids[index+1] = ids[index-1]
            ids.tofile(folder / "frame-index.bin")
            result, times = VERIFY["measure"](path, "dark", "layer", chart, display=True)
            self.assertIn("display out of order", result["outside"])
            self.assertNotIn("stream out of order", result["outside"])
            self.assertEqual(set(result["final"].values()), {0})
            step = int(96-offsets[index-1])
            first = next(i for i in range(offsets.argmax(), index) if offsets[i] == offsets[index-1])
            self.assertEqual(times["display"][step], data["display_ms"][first]-data["events"][step-1]["ms"])

    def grade(self, app, rate, edit=None):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / str(rate)
            shutil.copytree(STUDY / app / str(rate), path)
            if edit:
                trace = path / "timeline.json"
                data = json.loads(trace.read_text())
                edit(data)
                trace.write_text(json.dumps(data))
            sweep = dict(order=[60, 120], face=(abs(X) < 72) & (abs(Y) < 21), pixels={}, sets=[])
            return VERIFY["measure"](path, "light", app, self.chart, True, sweep)[0]

    def test_stale_frame_never_counts_as_input(self):
        result = self.grade("deferred", 120)
        self.assertGreater(result["initial_stream"], 0)
        self.assertEqual(result["stream_steps"], 0)
        self.assertIsNone(result["final"]["metal"])
        self.assertEqual(result["skipped"], result["submitted"])
        self.assertEqual(result["pending"], 0)
        self.assertIn("stale initial frame", result["outside"])

    def test_absent_callback_is_not_a_skip(self):
        result = self.grade("updates", 120, lambda d: d["drawables"][-1].pop("presented_ms"))
        self.assertEqual(result["pending"], 1)
        self.assertEqual(result["skipped"], result["submitted"] - 1)
        self.assertIn("incomplete callbacks", result["outside"])

    def test_endpoint_encoding_does_not_prove_presentation(self):
        result = self.grade("updates", 60)
        self.assertEqual(result["final"]["encoded"], 384)
        self.assertIn("metal final offset", result["outside"])
        self.assertIn("still final offset", result["outside"])
        self.assertEqual(result["repeats_first_second"] + result["repeats_second_second"], 0)

    def test_isolated_launch_rejects_reuse_and_overlap(self):
        launches = {}
        launch = VERIFY["isolated_launch"]
        trial = dict(process_id=7, start_host_ms=10, observation_end_ms=5000)
        launch(trial, launches, "first")
        with self.assertRaisesRegex(AssertionError, "reused process"):
            launch(dict(trial, start_host_ms=5100), launches, "reuse")
        with self.assertRaisesRegex(AssertionError, "overlap"):
            launch(dict(trial, process_id=9, start_host_ms=5009), launches, "overlap")
        launch(dict(trial, process_id=9, start_host_ms=5100), launches, "second")
        self.assertEqual(launches, {7: 5010, 9: 10100})

    def test_default_cannot_silently_request_layer(self):
        with self.assertRaisesRegex(AssertionError, "unexpected layer request"):
            self.grade("gpui", 60, lambda d: d["receipts"][0].update(layer_us=2))

    def test_restart_disambiguates_identical_positions_and_ignores_the_hold(self):
        held, steps = VERIFY["restart_changes"](
            [0, 380, 383, 384, 384, 384, 380, 380, 379, 336], [0, 8, 9, 10, 20, 2012, 2060, 2065, 2070, 3000], 2010)
        self.assertEqual(held, 384)
        self.assertEqual([i for i, ms in steps], [380, 383, 384, 388, 389, 432])
        self.assertEqual(VERIFY["restart_metrics"](steps, 2010),
                         dict(first_step=4, first_change_ms=50, first_eight=2, positions=3))

    def test_frozen_at_return_endpoint_does_not_count_as_a_restart(self):
        held, steps = VERIFY["restart_changes"]([0, 336, 336, 336], [0, 10, 2020, 3010], 2010)
        self.assertEqual(held, 336)
        self.assertEqual(VERIFY["restart_metrics"](steps, 2010),
                         dict(first_step=None, first_change_ms=None, first_eight=0, positions=0))

    def test_late_idle_frame_is_a_regression_not_an_extra_return_step(self):
        held, steps = VERIFY["restart_changes"](
            [0, 384, 384, 383, 384, 383, 382], [0, 10, 2000, 2015, 2023, 2032, 2040], 2010)
        self.assertEqual(held, 384)
        self.assertEqual([i for i, _ in steps], [384, 385, 384, 385, 386])
        self.assertEqual(VERIFY["restart_metrics"](steps, 2010),
                         dict(first_step=1, first_change_ms=5, first_eight=2, positions=2))

    def test_pixel_audit_includes_display_only_variants_and_repeated_tiles(self):
        frames = np.zeros((4, 2, 2, 3), dtype=np.uint8)
        frames[2, 0, 0, 0] = 1
        frames[3, 1, 1, 2] = 255
        streams = {"window": [0, 1, 1], "display": [0, 2, 3]}
        changes = VERIFY["pixel_variants"](frames, [0, 13, 13, 13], streams)
        self.assertEqual(changes, [dict(offset=13, pixels=2, max_channel_range=255,
            tiles={"1": {"window": 2}, "2": {"display": 1}, "3": {"display": 1}})])

    def make_pulses(self):
        events = [{"ms": 0} for _ in range(384)]
        pulses = []
        for gap in VERIFY["PULSE_GAPS"]:
            requested = events[-1]["ms"] + 2000
            pulses.append(dict(requested_ms=requested, minimum_gap_ms=gap))
            first = requested+8
            events.append(dict(ms=first, callback_ms=first))
            if gap >= 0:
                events.append(dict(ms=first+gap+8, callback_ms=first+gap+8))
        times = {step: 5 for step in range(385, len(events)+1)}
        views = [dict(step=i, ms=events[i-1]["ms"]+1) for i in times]
        return dict(events=events, pulses=pulses, views=views, observation_end_ms=events[-1]["ms"]+2000), times

    def test_pulse_distinguishes_skips_from_late_changes(self):
        data, times = self.make_pulses()
        times[385] = 9  # One ms after dispatch of the second event.
        del times[387]
        issues = []
        rows = VERIFY["pulse_metrics"](data, {"stream": times}, issues)
        self.assertEqual([r["stream"]["first"] for r in rows[:3]], ["late", "missing", "before"])
        self.assertEqual(rows[4]["stream"]["first"], "single")
        self.assertIsNone(rows[4]["gap_ms"])
        self.assertTrue(all(r["stream"]["settled"] for r in rows))
        self.assertEqual(issues, [])

    def test_pulse_rejects_short_idle_and_early_follow_up(self):
        data, _ = self.make_pulses()
        data["pulses"][3]["requested_ms"] -= 20
        with self.assertRaisesRegex(AssertionError, "short idle"):
            VERIFY["pulse_plan"](data)
        data, _ = self.make_pulses()
        data["events"][387]["callback_ms"] -= 10
        with self.assertRaisesRegex(AssertionError, "early follow-up"):
            VERIFY["pulse_plan"](data)

    def test_pulse_position_cannot_arrive_during_the_next_trial(self):
        data, times = self.make_pulses()
        times[393] = 2001  # The single-event control missed its resting deadline.
        issues = []
        rows = VERIFY["pulse_metrics"](data, {"metal": times}, issues)
        self.assertEqual(rows[4]["metal"]["first"], "missing")
        self.assertFalse(rows[4]["metal"]["settled"])
        self.assertIn("metal missed resting position at step 393", issues)

    def test_pulse_repeat_can_present_a_skipped_original(self):
        data, times = self.make_pulses()
        data.update(schedule="updates-direct", drawables=[
            dict(step=385, presented_ms=0), dict(step=385, presented_ms=data["events"][384]["ms"]+5)])
        issues = []
        rows = VERIFY["pulse_metrics"](data, {"metal": times}, issues)
        self.assertEqual(rows[0]["initial_draw"]["presented_submission"], 2)
        self.assertIn("unexpected repeat at step 385", issues)

    def test_shared_atlas_preserves_every_frame_and_its_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            folders = [Path(tmp)/name for name in ("a", "b")]
            source = np.arange(3 * 2 * 4 * 4, dtype=np.uint8).reshape(3, 2, 4, 4)
            trials = [source[[0, 1, 0]], source[[2, 0, 2, 1]]]
            for folder, pixels in zip(folders, trials):
                folder.mkdir()
                pixels.tofile(folder/"frames.bgra")
            atlas = Path(tmp)/"shared.webp"
            for _ in range(2):
                frames, ids = indexed_recordings(folders, atlas, (4, 2))
                self.assertEqual(len(frames), 3)
                for folder, pixels in zip(folders, trials):
                    np.testing.assert_array_equal(frames[ids[folder]], pixels[:, :, :, 2::-1])
                    (folder/"frames.bgra").unlink(missing_ok=True)

    def test_unindexed_atlas_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            source = np.arange(2 * 2 * 4 * 4, dtype=np.uint8).reshape(2, 2, 4, 4)
            source.tofile(folder/"frames.bgra")
            for _ in range(2):
                frames = recorded_frames(folder, 2, dimensions=(4, 2))
                np.testing.assert_array_equal(frames, source[:, :, :, 2::-1])
                (folder/"frames.bgra").unlink(missing_ok=True)

    def test_incomplete_observation_cannot_pass(self):
        with self.assertRaises(AssertionError):
            self.grade("gpui", 60, lambda d: d.update(observation_end_ms=d["events"][-1]["ms"] + 1500))


if __name__ == "__main__":
    unittest.main()
