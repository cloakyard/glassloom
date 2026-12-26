"""Re-grip receipt, independent still and command-relative measurement checks."""
import json
from pathlib import Path
import runpy
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

scripts = Path(__file__).resolve().parent
with patch.object(sys, "path", [str(scripts), *sys.path]):
    grader = runpy.run_path(str(scripts / "verify-slider-regrip.py"))


class RegripTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.folder = Path(work.name)
        # A lossless 2× row for each presentation, with a 19 pt resting cap.
        times, rows, events, values = [], [], [], []
        start = 0
        for name, origin, target, count, hold in grader["plan"]():
            commands = [start + 18 * i for i in range(count)]
            end = commands[-1] + hold
            events.append(dict(name=name, times=commands, end=end, to=target, **{"from": origin}))
            values.append(5000 if target == 180 else 7500)
            for t in range(start, end, 10):
                x = target
                if name.startswith("drag"):
                    x = origin + (target - origin) * sum(c <= t for c in commands) / count
                span = 26
                if name.startswith(("press", "catch")):
                    span = 22 if t - start < 80 else 26
                if name.startswith(("drop", "release")):
                    span = 22 if t - start < 130 else 19
                if name == "rest":
                    span = 19
                row = np.zeros((400, 3), dtype=np.uint8)
                center = 200 + int(2 * (x - 180))
                row[center - span:center + span] = 255
                rows.append(row)
                times.append(t)
            start = end
        self.rows = np.array(rows)
        self.info = dict(key=True, scale=2, windowHeightPx=682, reduceMotion=False,
                         reduceTransparency=False, increaseContrast=False, dark=False,
                         os="macOS fixture", schedule="smooth-double", changes=24,
                         declined=0, events=events, phaseValues=values, final=5000, frames_ms=times)
        self.still = np.zeros((682, 720, 3), dtype=np.uint8)
        self.still[-348, 160:560] = self.rows[-1]

    def measure(self):
        Image.fromarray(self.rows).save(self.folder / "sections.png")
        Image.fromarray(self.still).save(self.folder / "settled.png")
        (self.folder / "timeline.json").write_text(json.dumps(self.info))
        return grader["recording"](self.folder, "light", "smooth-double")

    def test_packed_rows_and_host_receipts(self):
        run, row = self.measure()
        np.testing.assert_array_equal(run.rows, self.rows)
        self.assertEqual(len(row["phase_values"]), 31)
        self.assertEqual(row["changes"], 24)
        self.assertEqual([leg["gap_ms"] for leg in row["legs"]], [44, 80, 110, 80, 44, 110])
        self.assertEqual(json.loads(json.dumps(row, allow_nan=False)), row)

    def test_bad_host_values_clock_mode_and_edit_count(self):
        for values, reason in [
            (dict(phaseValues=self.info["phaseValues"][:-1]), "host values"),
            (dict(phaseValues=[5000] * 31), "host values"),
            (dict(changes=25), "edits"), (dict(declined=1), "edits"),
            (dict(schedule="smooth"), "tracking mode"), (dict(windowHeightPx=681), "window"),
            (dict(frames_ms=[0, 200, 100, 7500]), "frame clock"),
        ]:
            with self.subTest(reason=reason), patch.dict(self.info, values):
                with self.assertRaisesRegex(ValueError, reason):
                    self.measure()

    def test_interrupted_or_misdirected_gesture(self):
        for change, reason in [({"to": 180}, "command"), ({"name": "drag-1"}, "command"),
                               ({"times": [640, 658, 676, 740]}, "timing")]:
            with patch.dict(self.info["events"][2], change), self.assertRaisesRegex(ValueError, reason):
                self.measure()

    def test_stale_intermediate_position_release_and_recovery(self):
        first = {e["name"]: e["times"][0] for e in self.info["events"]}
        times = np.array(self.info["frames_ms"])
        original = self.rows.copy()
        for a, b, source, error in [
            ("drag-0", "drop-0", "rest", "intermediate travel"),
            ("drop-2", "release-2", "release-2", "visible release"),
            ("catch-3", "release-3", "rest", "Unsettled"),
        ]:
            self.rows = original.copy()
            idx = np.searchsorted(times, first[source]) - 1 if source != "rest" else 0
            self.rows[(times >= first[a]) & (times < first[b])] = original[idx]
            with self.assertRaisesRegex(ValueError, error):
                self.measure()

    def test_still_cannot_disagree_with_last_frame(self):
        self.still[-348] = np.roll(self.still[-348], 1, axis=0)
        with self.assertRaisesRegex(ValueError, "independent still"):
            self.measure()

    def test_shorter_gap_and_separate_catch_and_release_clocks(self):
        def make(mode, gap):
            # The second trace jumps at +50 ms, outside the 44 ms overlap.
            # Its catch then differs for exactly one 11 ms frame.
            leg = dict(drop=10, gap=gap, catch=10 + gap, release=300 + gap, trough=21)
            return SimpleNamespace(mode=mode, os="fixture", theme="light", legs=[leg],
                                   times=np.array([0, 10, 60, 10 + gap, 21 + gap, 300 + gap, 600]),
                                   center=np.zeros(7), width=np.array([26, 23, 21, 24, 26, 19, 19]))
        ref, probe = make("swiftui", 44), make("smooth-double", 60)
        ref.times[2] = 50
        ref.width[2] = 23
        probe.width[3] = 22
        result = grader["compare"](ref, probe)
        self.assertEqual(result["max_gap_difference_ms"], 16)
        self.assertEqual(result["drop_mae_pt"], 0)
        self.assertEqual(result["catch_mae_pt"], 0.1)
        self.assertEqual(result["release_mae_pt"], 0)


if __name__ == "__main__":
    unittest.main()
