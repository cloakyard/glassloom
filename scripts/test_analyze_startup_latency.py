"""Protect the aligned Metal comparison against mixed clocks and sampling bias."""
import json
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from analyze_startup_latency import ROOT, analyze, at_p95, gap_profile, matched_changes, observations, summarize, timing
from test_startup_frames import extra, scheduled


class StartupLatency(unittest.TestCase):
    def test_exact_p95_frame_and_fixed_suffix(self):
        trace = scheduled()
        # Six later updates are slower. The next slowest is at rank 114.
        row = trace["drawables"][24]
        start = trace["updates"][24][1]
        row.update(encoded=start+4, drawable_wait_ms=.25, gpu_start=start+5, gpu_end=start+7,
                   presented=start+21)
        for other in trace["drawables"][-6:]:
            other["presented"] += 2
        rows = observations(trace)
        self.assertEqual(len(rows), 120)
        peak = at_p95(rows)
        self.assertEqual(peak["step"], 25)
        self.assertEqual([peak[k] for k in ("drawable_wait", "other_to_encode", "encode_to_gpu",
                                             "execution", "after_gpu", "total")], [.25, 3.75, 1, 2, 14, 21])
        self.assertEqual(at_p95(rows[-60:])["step"], 141)

    def test_extra_draw_and_skipped_replacement_preserve_position_identity(self):
        trace = scheduled()
        extra(trace, 25)
        extra(trace, 24)
        rows = observations(trace)
        self.assertEqual(rows[0]["total"], 20)
        self.assertEqual(sum(r["extra"] for r in rows), 1)
        self.assertAlmostEqual(rows[0]["previous_encode_gap"], 1000/60 - 9)
        trace["drawables"][25]["presented"] = 0
        replacement = observations(trace)[0]
        self.assertEqual((replacement["step"], replacement["total"], replacement["schedule"]),
                         (25, 28, "repeat_idle"))

    def test_exclude_interwindow_and_cutoff_gaps_and_count_strictly_long_gaps(self):
        one = [dict(start=t, presented=t+20) for t in (0, 12.5, 25.001)]
        two = [dict(start=t, presented=t+25) for t in (9000, 9007)]
        result = timing([one, two], 120)
        self.assertEqual(result["start"], result["presented"])
        self.assertEqual(result["start"]["intervals"], 3)
        self.assertEqual(result["start"]["long_gaps"], 1)
        self.assertEqual(result["start"]["drift_ms"], 7.001)
        self.assertEqual(timing([one[1:]], 120)["start"]["long_gaps"], 1)
        with self.assertRaisesRegex(AssertionError, "clock"):
            timing([two[::-1]], 60)

    def test_gap_bins_have_no_overlap_and_use_scheduler_age(self):
        rows = observations(scheduled())[:5]
        for row, gap in zip(rows, (.5, .999, 1, 4.999, 5), strict=True):
            row.update(previous_encode_gap=gap, age_ns=1_000_000_000)
        rows[0]["age_ns"] -= 1
        profile = gap_profile([rows])
        self.assertEqual([profile[k]["positions"] for k in ("under_1", "1_to_5", "at_least_5")], [1, 2, 1])
        self.assertIsNone(gap_profile([rows[:1]])["under_1"]["medians_ms"])

    def test_window_median_is_distinct_from_pooled_p95_and_paired_change(self):
        rows = observations(scheduled())
        high = [dict(row, total=40) for row in rows]
        report = summarize([rows, high], 60)
        self.assertEqual((report["median_window_p95_ms"], report["pooled_p95_ms"]), (30, 40))
        changes = matched_changes([(10, 9), (20, 19), (30, 30), (40, 50)])
        self.assertEqual(changes, dict(lower=2, higher=1, equal=1, median_delta_ms=-.5))

    @patch("builtins.print")
    def test_archived_scores_display_start_and_trace_authenticity(self, _):
        report = analyze(ROOT)
        self.assertEqual(len(report["windows"]), 12)
        for rates in report["rates"].values():
            for data in rates.values():
                self.assertEqual(data["full"]["positions"], 720)
                self.assertEqual(data["last_60"]["start"]["intervals"], 354)
        with TemporaryDirectory() as temp:
            folder = copytree(ROOT / "before", Path(temp) / "before")
            result = folder / "results.json"
            saved = result.read_text()
            result.write_text("{}")
            with self.assertRaisesRegex(AssertionError, "scores"):
                analyze(Path(temp))
            result.write_text(saved)
            trace = folder / "forward-1920-independent-60.json"
            trace.write_text(json.dumps({}))
            with self.assertRaisesRegex(AssertionError, "launch order"):
                analyze(Path(temp))
