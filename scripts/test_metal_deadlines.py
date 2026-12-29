"""Exercise frame attribution with clocks independent of machine timing."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from animation_frames import measure
from metal_deadlines import diagnose, regrade
from test_animation_frames import trial


def score(trace):
    return diagnose(trace, measure(trace, 1920, "independent", 60))


class MetalDeadlines(unittest.TestCase):
    def test_disjoint_categories_and_exact_budget(self):
        trace = trial()
        # A slow handler, long GPU-to-screen wait, both, and a sum of short stages.
        for row, (_, t, _), end, total in zip(
                trace["drawables"][24:], trace["updates"][24:],
                [19, 3, 19, 10, 4, 4], [20, 20, 36, 20, 16.6666, 16.6667]):
            row.update(gpu_end=t+end, gpu_ms=end-2, presented=t+total)
        counts, _, _ = score(trace)
        self.assertEqual(counts["through_gpu_only"], 1)
        self.assertEqual(counts["after_gpu_only"], 1)
        self.assertEqual(counts["both"], 1)
        self.assertEqual(counts["combined"], 116)
        self.assertEqual(counts["over_budget"], 119)
        self.assertEqual(counts["execution_over"], 2)
        self.assertEqual(counts["excluding_execution_over"], 116)

    def test_stage_times_belong_to_one_p95_frame(self):
        trace = trial()
        # Six slower frames make step 25 the nearest-rank p95. Shift both
        # ending timestamps of that step to give it a unique stage breakdown.
        row = trace["drawables"][24]
        start = trace["updates"][24][1]
        row.update(encoded=start+4, gpu_start=start+5, gpu_end=start+10, gpu_ms=5,
                   drawable_wait_ms=.25, presented=start+21)
        for other in trace["drawables"][-6:]:
            other["presented"] += 3
        _, _, frame = score(trace)
        self.assertEqual(frame, dict(step=25, total=21, drawable_wait=.25, other_to_encode=3.75,
                                     encode_to_gpu=1, execution=5, after_gpu=11))

    def test_replacement_and_repeat_are_distinct(self):
        trace = trial()
        rows = trace["drawables"]
        original = rows[24]
        rows.insert(25, dict(original, presented=original["presented"]+1, scheduler_receipt=True))
        original["scheduler_receipt"] = False
        rows.insert(23, dict(rows[23], presented=0))
        counts, repeats, _ = score(trace)
        self.assertEqual((counts["warmup_repeats"], counts["replacements"]), (0, 1))
        self.assertEqual((repeats, counts["repeats_with_late_receipt"]), ([25], 1))
        self.assertEqual(counts["updates"], 120)

    def test_reject_invalid_delivery_and_disagreements(self):
        trace = trial()
        grade = measure(trace, 1920, "independent", 60)
        for change in [dict(presented=119), dict(missing_callbacks=1), dict(over_budget=0),
                       dict(latency_p95_ms=334)]:
            with self.subTest(change=change), self.assertRaises(AssertionError):
                diagnose(trace, dict(grade, **change))

    def test_missing_warmup_and_unknown_callback_are_distinct(self):
        trace = trial()
        grade = measure(trace, 1920, "independent", 60)
        trace["drawables"][0]["presented"] = 0
        counts, _, _ = diagnose(trace, grade)
        self.assertEqual((counts["warmup_missing"], counts["updates"]), (1, 120))
        del trace["drawables"][0]["presented"]
        with self.assertRaisesRegex(AssertionError, "callback"):
            diagnose(trace, grade)

    @patch("metal_deadlines.frame_study.verify", return_value={"runs": [1]})
    def test_reject_stale_scores(self, _):
        with TemporaryDirectory() as tmp:
            Path(tmp, "results.json").write_text(json.dumps({"runs": []}))
            with self.assertRaisesRegex(AssertionError, "Original scores"):
                regrade(Path(tmp), "matrix")
