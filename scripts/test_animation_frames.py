"""Deterministic checks for the Metal animation comparison."""
import unittest
from unittest.mock import patch

from animation_frames import capture_run, measure
from test_layer_reuse import fixture


def trial():
    trace = fixture()
    del trace["wheel_queued"], trace["layer"]
    for row in trace["drawables"]:
        row["transaction"] = False
    return trace


def score(trace):
    return measure(trace, 1920, "independent", 60)


class AnimationFrames(unittest.TestCase):
    def test_disallow_inherited_button_overrides(self):
        with patch.dict("os.environ", GLASS_BUTTON_DEFER_REPEATS="off"), self.assertRaises(ValueError):
            capture_run("trace", "probe", 1920, "independent", 60)

    def test_reject_late_work_and_reordered_encodes(self):
        t = trial()
        rows = t["drawables"]
        rows[1], rows[2] = rows[2], rows[1]
        with self.assertRaisesRegex(AssertionError, "Reordered"):
            score(t)
        t = trial()
        extra = t["drawables"][-1].copy()
        for key in ("encoded", "gpu_start", "gpu_end", "presented"):
            extra[key] += 2000
        t["drawables"].append(extra)
        with self.assertRaisesRegex(AssertionError, "idle"):
            score(t)

    def test_separate_warmup_and_measured_cost(self):
        t = trial()
        rows = t["drawables"]
        # A skipped submission still consumed GPU time. Its replacement
        # delivers the same update and cannot inflate the presentation rate.
        for i in (24, 23):
            rows.insert(i, dict(rows[i], presented=0))
        report = score(t)
        self.assertEqual((report["warmup_repeats"], report["repeats"]), (1, 1))
        self.assertEqual(report["repeated_gpu_ms"], 4)
        self.assertEqual(report["total_gpu_ms"], 292)
        self.assertEqual(report["presented"], 120)
        self.assertEqual(report["submissions"], 121)

    def test_missing_callback_even_if_another_drawable_succeeded(self):
        t = trial()
        other = t["drawables"][0].copy()
        del other["presented"]
        t["drawables"].append(other)
        with self.assertRaisesRegex(AssertionError, "callback"):
            score(t)

    def test_reject_lost_steps_and_changed_work(self):
        for i in (0, 23, 24, 143):
            t = trial()
            t["drawables"][i]["presented"] = 0
            with self.subTest(step=i+1), self.assertRaises(AssertionError):
                score(t)
        t = trial()
        t["drawables"][0]["copied_pixels"] += 1
        with self.assertRaisesRegex(AssertionError, "workload"):
            score(t)
