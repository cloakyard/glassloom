"""Negative controls for the sustained Metal verifier. Run with the measurement Python."""
import json
import runpy
import shutil
import tempfile
import unittest
from pathlib import Path

from button_scroll_metrics import X, Y, reference

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "evidence/interaction/button/scroll/sustained/light"
VERIFY = runpy.run_path(str(ROOT / "scripts/verify-button-presentation.py"))
VERIFY["APPS"].update(deferred="deferred", updates="updates")


class PresentationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chart = reference("stripes")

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

    def test_incomplete_observation_cannot_pass(self):
        with self.assertRaises(AssertionError):
            self.grade("gpui", 60, lambda d: d.update(observation_end_ms=d["events"][-1]["ms"] + 1500))


if __name__ == "__main__":
    unittest.main()
