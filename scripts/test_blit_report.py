"""Check paired launch order, timing ties and independent delivery failures."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from blit_report import check_pixels, summary, verify
from blit_study import sequence


class BlitReport(unittest.TestCase):
    def setUp(self):
        self.runs = []
        for _, order, width, mode, hz, build in sequence():
            before = build == "before"
            self.runs.append(dict(order=order, build=build, width=width, height=width*9//16,
                                  mode=mode, target_hz=hz, gpu_p95_ms=2. if before else 1.,
                                  latency_p95_ms=20., interval_p95_ms=16.67, delivered_hz=60.,
                                  pixels_per_draw=100 if before or width == 3840 else 80,
                                  updates=120, presented=120, unsubmitted=0, unseen=0, submissions=120,
                                  skipped=0, missing_callbacks=0, idle_submissions=0,
                                  estimated_missed_slots=0, over_budget=120))
        self.report = dict(runs=self.runs)

    def test_reversed_build_order_and_medians(self):
        # In reverse launch order the candidate comes first.
        self.runs[-2].update(gpu_p95_ms=2.999, latency_p95_ms=21., interval_p95_ms=25.)
        self.runs[1].update(latency_p95_ms=19.)
        result = summary(self.report)
        self.assertEqual(len(result["cases"]), 16)
        case = result["cases"][0]
        self.assertEqual(case["medians"]["gpu_p95_ms"], dict(before=2., after=1.9995))
        self.assertEqual(case["medians"]["interval_p95_ms"]["after"], 20.835)
        self.assertEqual(case["medians"]["latency_p95_ms"], dict(before=20., after=20.))
        self.assertEqual(case["directions"]["latency_p95_ms"], dict(forward="lower", reverse="higher"))
        for metric in ("gpu_p95_ms", "latency_p95_ms"):
            self.assertEqual(result["direction_counts"][metric]["both_orders"]["opposite"], 1)
        self.assertEqual(result["direction_counts"]["gpu_p95_ms"]["forward"]["lower"], 16)
        self.assertEqual(result["direction_counts"]["gpu_p95_ms"]["reverse"]["lower"], 15)

    def test_ties_and_mixed_orders_are_disjoint(self):
        self.runs[1]["gpu_p95_ms"] = 2.
        self.runs[-4]["gpu_p95_ms"] = 2.
        self.runs[5]["gpu_p95_ms"] = self.runs[-6]["gpu_p95_ms"] = 2.
        self.runs[7]["gpu_p95_ms"] = self.runs[-8]["gpu_p95_ms"] = 2.001
        counts = summary(self.report)["direction_counts"]
        gpu = counts["gpu_p95_ms"]
        for order in ("forward", "reverse"):
            self.assertEqual(gpu[order], dict(lower=13, tied=2, higher=1))
        self.assertEqual(gpu["both_orders"], dict(lower=12, tied=1, higher=1, one_tie=2, opposite=0))
        self.assertEqual(counts["latency_p95_ms"]["both_orders"]["tied"], 16)

    def test_delivery_failures_and_raw_budget_count_are_independent(self):
        self.runs[0].update(presented=118, unsubmitted=1, unseen=1, skipped=2, missing_callbacks=3,
                            idle_submissions=4, estimated_missed_slots=5)
        self.runs[1].update(latency_p95_ms=16.667, over_budget=6)
        self.runs[-2].update(latency_p95_ms=16.667, over_budget=7)
        result = summary(self.report)
        values = result["delivery"]["before"]["60"]
        for field in ("unsubmitted", "unseen", "skipped", "missing_callbacks",
                      "idle_submissions", "estimated_missed_slots"):
            self.assertEqual(values[field], self.runs[0][field])
        self.assertEqual(values["presented"], 16*120 - 2)
        self.assertEqual(result["delivery"]["before"]["120"]["presented"], 16*120)
        self.assertEqual(result["delivery"]["after"]["60"]["latency_budget_failures"], 15)
        self.assertEqual(result["direction_counts"]["gpu_p95_ms"]["both_orders"]["lower"], 16)

    def test_incomplete_or_mislabeled_order_fails(self):
        for runs in (self.runs[:-1], self.runs[::-1], self.runs + self.runs[:1]):
            with self.assertRaises(ValueError):
                summary(dict(runs=runs))

    def test_matching_offscreen_costs_and_raw_receipt(self):
        offscreen = dict(runs=[dict(width=r["width"], height=r["height"], layout=r["mode"],
                                    copied_pixels=dict(untrimmed=100, planned=r["pixels_per_draw"]))
                               for r in self.runs if r["build"] == "after"
                               and r["order"] == "forward" and r["target_hz"] == 60])
        check_pixels(summary(self.report)["cases"], offscreen)
        offscreen["runs"][0]["copied_pixels"]["planned"] += 1
        with self.assertRaisesRegex(ValueError, "offscreen"):
            check_pixels(summary(self.report)["cases"], offscreen)
        with tempfile.TemporaryDirectory() as path, patch("blit_study.verify", return_value=self.report):
            root = Path(path)
            (root / "results.json").write_text(json.dumps(self.report))
            original = verify(root)
            self.runs[0]["gpu_p95_ms"] = 2.1
            self.runs[-1]["gpu_p95_ms"] = 1.9
            changed = summary(self.report)
            self.assertEqual(original["cases"], changed["cases"])
            self.assertNotEqual(original["results_sha256"], changed["results_sha256"])
            with self.assertRaisesRegex(ValueError, "verified traces"):
                verify(root)
