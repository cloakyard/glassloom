"""Controls for measured Metal order versus decoded window order in the Brick reversal."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from button_order import inspect, metal_order, reference, severity

ROOT = Path(__file__).resolve().parents[1] / "evidence/interaction/apple-27/mac-0.3/button"


def draw(identifier, step, shown, transaction=0):
    return dict(id=identifier, step=step, transaction=transaction, image_x_px=-2*step,
                encoded_ms=identifier, presented_ms=shown, callback_ms=shown+1)


class ButtonOrder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chart = reference("brick")

    def test_archived_regressions_match_two_window_transitions_and_a_good_endpoint(self):
        row, _, _ = inspect(ROOT/"light/layer/brick-2", self.chart)
        self.assertTrue(row["returned"])
        self.assertEqual(row["verdict"], "regressed")
        metal = row["metal"]["reversals"]
        for pairs in (metal, row["stream_reversals"]):
            self.assertEqual([p["steps"] for p in pairs], [[79, 78], [92, 91]])
        self.assertEqual([p["gap_ms"] for p in metal], [8.332, 8.333])
        self.assertEqual([p["encoding_lead_ms"] for p in metal], [1.468, 1.267])
        for pair, ids in zip(metal, [[625, 624], [655, 654]], strict=True):
            self.assertEqual([group[0]["id"] for group in pair["drawables"]], ids)
            self.assertEqual([group[0]["transaction"] for group in pair["drawables"]], [1, 0])
        self.assertEqual([p["gap_ms"] for p in row["stream_reversals"]], [9.942, 8.678])

    def test_distinct_step_ties_are_unverified_with_separate_window_observations(self):
        row, _, _ = inspect(ROOT/"light/layer/brick-1", self.chart)
        self.assertEqual(row["verdict"], "unverified")
        self.assertEqual(row["metal"]["reversals"], [])
        self.assertEqual(len(row["metal"]["ambiguous"]), 4)
        for tie in row["metal"]["ambiguous"]:
            self.assertTrue(set(tie["first_window_steps"]) <= set(tie["steps"]))

    def test_repeated_drawables_and_callback_arrival_order_are_not_motion(self):
        rows = [draw(1, 14, 21), draw(2, 14, 20), draw(3, 14, 20, 1), draw(4, 15, 22)]
        rows[0]["callback_ms"] = 35
        result = metal_order(rows)
        self.assertEqual(result["tied_stamps"], 1)
        self.assertEqual(result["ambiguous"], [])
        self.assertEqual(result["reversals"], [])

    def test_equal_ms_are_never_ordered_by_id_or_encoding(self):
        result = metal_order([draw(1, 15, 22), draw(2, 17, 20), draw(3, 19, 22, 1)])
        self.assertEqual(result["reversals"], [])
        self.assertEqual(result["ambiguous"][0]["steps"], [15, 19])
        self.assertIsNone(result["last_step"])

    def test_largest_drop_and_failed_recovery(self):
        rows = [draw(1, 11, 25), draw(2, 15, 17), draw(3, 16, 34, 1), draw(4, 19, 32)]
        pairs = metal_order(rows)["reversals"]
        self.assertEqual(severity(pairs), dict(reversals=2, worst_steps=4, max_gap_ms=8))
        self.assertEqual(pairs[0]["next_at_or_beyond_ms"], 7)
        self.assertIsNone(pairs[1]["next_at_or_beyond_ms"])

    def test_queue_only_checks_both_gpui_schedules_and_every_acknowledgment(self):
        with tempfile.TemporaryDirectory() as tmp:
            for app in ("gpui", "layer"):
                case = Path(tmp)/"light"/app/"brick-1"
                shutil.copytree(ROOT/"light/gpui/brick-1", case)
                source = case/"timeline.json"
                data = json.loads(source.read_text())
                if app == "layer":
                    data["schedule"] = "layer"
                    for receipt in data["receipts"]:
                        receipt["layer_us"] = 0
                source.write_text(json.dumps(data))
                trial, _, _ = inspect(case, self.chart, queue_only=True)
                self.assertEqual(trial["verdict"], "ordered")
                self.assertEqual(trial.get("accepted_hints", 0), 96 if app == "layer" else 0)
                data["drawables"][1]["transaction"] = 1
                source.write_text(json.dumps(data))
                self.assertEqual(inspect(case, self.chart)[0]["verdict"], "ordered")
                self.assertEqual(inspect(case, self.chart, queue_only=True)[0]["verdict"], "failed")
                if app == "layer":
                    data["receipts"][12]["layer_us"] = -1
                    source.write_text(json.dumps(data))
                    with self.assertRaisesRegex(AssertionError, "missing layer request"):
                        inspect(case, self.chart, queue_only=True)

    def test_missing_callbacks_are_not_skips_and_last_offset_requires_actual_presentation(self):
        with tempfile.TemporaryDirectory() as tmp:
            case = Path(tmp)/"light/gpui/brick-1"
            shutil.copytree(ROOT/"light/gpui/brick-1", case)
            source = case/"timeline.json"
            data = json.loads(source.read_text())
            draws = data["drawables"]
            draws[0].pop("presented_ms")
            draws[0].pop("callback_ms")
            draws[1].pop("callback_ms")
            for row in draws:
                if row["step"] == 96:
                    row["presented_ms"] = 0
            source.write_text(json.dumps(data))
            trial, _, _ = inspect(case, self.chart)
            self.assertEqual(trial["verdict"], "failed")
            self.assertFalse(trial["returned"])
            self.assertEqual(trial["metal"]["pending"], 1)
            self.assertEqual(trial["metal"]["missing_callback_clock"], 1)
            self.assertEqual(trial["metal"]["skipped"], sum(r["step"] == 96 for r in draws))
            self.assertEqual(trial["metal"]["last_step"], 95)
            self.assertEqual(trial["final"]["still"], 0)


if __name__ == "__main__":
    unittest.main()
