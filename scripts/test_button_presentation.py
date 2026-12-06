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
