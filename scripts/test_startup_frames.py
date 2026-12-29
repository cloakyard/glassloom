"""Check opt-in startup instrumentation with a deterministic scheduler clock."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from frame_study import capture_case
from startup_frames import capture, compare, measure, sequence, summarize, verify
from test_receipt_frames import sample


def scheduled():
    trace = sample()
    trace["window_open_ms"] = -500
    for row, (_, stamp, _) in zip(trace["drawables"], trace["updates"], strict=True):
        age = round((500 + stamp) * 1_000_000)
        branch = "animation_eligible" if age < 900_000_000 else (
            "retry_reserve" if age < 1_000_000_000 else "ordinary")
        row.update(schedule=branch, schedule_has_input=False, schedule_elapsed_ns=age)
    return trace


def extra(trace, step, branch="repeat_idle"):
    original = trace["drawables"][step - 1]
    repeat = dict(original, schedule=branch, scheduler_receipt=True,
                  schedule_elapsed_ns=original["schedule_elapsed_ns"] + 8_000_000)
    for field in ("encoded", "gpu_start", "gpu_end", "presented"):
        repeat[field] += 8
    trace["drawables"].insert(step, repeat)


def score(trace):
    return measure(trace, 1920, "independent", 60)


class StartupFrames(unittest.TestCase):
    def test_reserve_attribution_survives_boundary_during_drawable_wait(self):
        trace = scheduled()
        # Step 24 starts at 900 ms exactly. Step 30 starts at 1000 ms.
        extra(trace, 29)
        extra(trace, 24)
        row = score(trace)
        self.assertEqual(row["branches"], dict(animation_eligible=23, retry_reserve=6,
                                               ordinary=115, repeat_idle=2))
        self.assertEqual((row["warmup_repeats"], row["repeats"]), (1, 1))
        warm, later = row["extra_draws"]
        self.assertEqual(warm, dict(step=24, original="retry_reserve", reason="repeat_idle",
                                    original_age_ns=900_000_000, age_ns=908_000_000,
                                    original_receipt=False, receipt=True, original_shown=True, shown=True))
        self.assertEqual(later["step"], 29)
        self.assertEqual(row["presented"], 120)
        # Encoding can finish in the reserve even when the decision preceded it.
        original = trace["drawables"][23]
        original.update(schedule="animation_eligible", schedule_elapsed_ns=899_999_999)
        self.assertEqual(score(trace)["extra_draws"][0]["original"], "animation_eligible")

    def test_explicit_replacement_is_not_a_startup_retry(self):
        trace = scheduled()
        extra(trace, 25, "requested")
        trace["drawables"][24]["presented"] = 0
        draw, = score(trace)["extra_draws"]
        self.assertEqual(draw["reason"], "requested")
        self.assertFalse(draw["original_shown"])
        self.assertTrue(draw["shown"])

    def test_reject_uninstrumented_interrupted_or_misaligned_clocks(self):
        with self.assertRaisesRegex(AssertionError, "opening clock"):
            score(sample())
        for change in [dict(schedule_has_input=True), dict(schedule_has_input=0),
                       dict(schedule=""), dict(schedule="repeat_input"), dict(schedule="invented"),
                       dict(schedule_elapsed_ns=0), dict(schedule_elapsed_ns=True),
                       dict(schedule_elapsed_ns=930_000_000), dict(schedule="animation_eligible"),
                       dict(schedule_elapsed_ns=899_999_999)]:
            trace = scheduled()
            trace["drawables"][23].update(change)
            with self.subTest(change=change), self.assertRaises(AssertionError):
                score(trace)
        for invalid in (0, float("nan"), -700):
            trace = scheduled()
            trace["window_open_ms"] = invalid
            with self.subTest(invalid=invalid), self.assertRaises(AssertionError):
                score(trace)

    def test_one_second_is_exclusive_for_retry_and_repeat(self):
        for name in ("retry_reserve", "repeat_idle"):
            trace = scheduled()
            trace["drawables"][29]["schedule"] = name
            with self.subTest(name=name), self.assertRaises(AssertionError):
                score(trace)

    def test_optional_short_animation_uses_the_first_half_of_the_reserve(self):
        trace = scheduled()
        for index in (23, 24, 25):
            trace["drawables"][index]["schedule"] = "short_animation"
        self.assertEqual(score(trace)["branches"]["short_animation"], 3)
        for index in (22, 26):
            invalid = scheduled()
            invalid["drawables"][index]["schedule"] = "short_animation"
            with self.subTest(index=index), self.assertRaisesRegex(AssertionError, "short animation"):
                score(invalid)

    def test_compare_only_equivalent_workloads_and_verified_policies(self):
        trace = scheduled()
        for index in (23, 24, 25):
            trace["drawables"][index]["schedule"] = "short_animation"
        extra(trace, 28)
        row = dict(order="forward", **score(trace))
        before = dict(smoke=False, conditions={}, probe_sha256="a", runs=[
            dict(order="forward", **score(scheduled()))])
        after = dict(before, probe_sha256="b", runs=[row])
        summary = summarize([row])
        self.assertEqual((summary["repeats"], summary["reserve_repeats"]), (1, 1))
        for change in ({"smoke": True}, {"conditions": {"scale": 1}}, {"probe_sha256": "a"}):
            with self.subTest(change=change), self.assertRaises(AssertionError):
                compare(before, {**after, **change})
        for change in ({"display_start": True}, {"order": "reverse"}, {"pixels_per_draw": -1}, {"branches": {}},
                       {"extra_draws": [dict(original="retry_reserve", original_age_ns=949_999_999)]}):
            with self.subTest(change=change), self.assertRaises(AssertionError):
                compare(before, dict(after, runs=[{**row, **change}]))

    def test_default_capture_ignores_inherited_opt_in_and_seals_smoke_manifest(self):
        flags = []

        def probe(command, *, env, check, timeout):
            _, _, path, width, count, mode, hz = command
            flags.append(env.get("GLASS_FRAME_SCHEDULE"))
            self.assertEqual((width, count, mode, hz), ("1920", "24", "independent", "60"))
            trace = scheduled() if flags[-1] else sample()
            if flags[-1] == "display":
                trace["display_start"] = True
            path.write_text(json.dumps(trace))

        with TemporaryDirectory() as temp, patch("frame_study.subprocess.run", probe), \
                patch.dict("os.environ", {"GLASS_FRAME_SCHEDULE": "1"}, clear=True), patch("builtins.print"):
            root = Path(temp) / "trial"
            binary = Path(__file__)
            capture_case(Path(temp) / "normal.json", binary, 1920, 24, "independent", 60)
            capture(root, binary, smoke=True)
            aligned = Path(temp) / "display"
            capture(aligned, binary, smoke=True, display_start=True)
            self.assertEqual(flags, [None, "1", "display"])
            self.assertTrue(verify(aligned, smoke=True, display_start=True)["runs"][0]["display_start"])
            for folder, mode in [(root, True), (aligned, False)]:
                with self.assertRaisesRegex(AssertionError, "animation starts"):
                    verify(folder, smoke=True, display_start=mode)
            self.assertEqual(len(verify(root, smoke=True)["runs"]), 1)
            with self.assertRaises(ValueError):
                verify(root)
            (root / next(sequence())[0]).write_text("{}")
            with self.assertRaisesRegex(AssertionError, "trace or launch order"):
                verify(root, smoke=True)

    def test_display_start_requires_confirmation_from_an_animation_probe(self):
        for options in ({}, {"schedule": True, "wheel": True}, {"schedule": True, "link": 1},
                        {"schedule": True, "pacing": "confirmed"}):
            with self.subTest(options=options), self.assertRaisesRegex(ValueError, "standard animation"):
                capture_case(None, None, 1920, 24, "independent", 60, display_start=True, **options)
        with TemporaryDirectory() as temp, patch("frame_study.subprocess.run"):
            path = Path(temp) / "trace.json"
            path.write_text(json.dumps(scheduled()))
            with self.assertRaisesRegex(ValueError, "Probe did not record"):
                capture_case(path, Path(__file__), 1920, 24, "independent", 60, schedule=True,
                             display_start=True)

    def test_full_study_reverses_every_workload_and_rejects_overrides(self):
        cases = list(sequence())
        self.assertEqual(len(set(row[0] for row in cases)), 12)
        self.assertEqual([r[2:] for r in cases[:6]], [r[2:] for r in reversed(cases[6:])])
        with patch.dict("os.environ", GLASS_BUTTON_DEFER_REPEATS="off"), self.assertRaises(ValueError):
            capture(None, None)


if __name__ == "__main__":
    unittest.main()
