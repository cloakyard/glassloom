"""Check the calibration strokes, host edits and command-relative comparisons."""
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
    strokes = runpy.run_path(str(scripts / "compare-slider-strokes"))


def fixture():
    start = 0
    events, values, times, rows = [], [], [], []
    for name, x, end, count, interval in strokes["plan"]():
        commands = [start + i * interval for i in range(count)]
        stop = commands[-1] + (420 if count > 1 else 400)
        events.append(dict(name=name, times=commands, end=stop, to=end, **{"from": x}))
        values.append(round(5000 + (end - 180) * 10000 / 232))
        for t in range(start, stop, 10):
            center = x + (end - x) * sum(c <= t for c in commands) / count
            middle = int(200 + 2 * (center - 180))
            span = 19 if name in ("rest", "release") else 26
            if name in ("lift", "release") and t - start < 80:
                span = 22
            if count > 1 and t < commands[-1] + 50:
                span = 28
            if count > 1 and 140 <= t - commands[-1] < 240:
                span = 24
            row = np.zeros((400, 3), dtype=np.uint8)
            row[middle - span:middle + span] = 255
            times.append(t)
            rows.append(row)
        start = stop
    receipt = dict(key=True, scale=2, windowHeightPx=682, reduceMotion=False, reduceTransparency=False,
                   increaseContrast=False, dark=False, os="fixture", schedule="smooth", changes=114,
                   declined=0, events=events, phaseValues=values, final=5000, frames_ms=times)
    return receipt, np.array(rows)


class SliderStrokeTests(unittest.TestCase):
    def test_schedule_separates_distance_interval_and_increment(self):
        paths = {(distance, distance / n, interval) for distance, n, interval in strokes["PATHS"]}
        self.assertTrue({(60, 5, interval) for interval in (10, 20, 40)} <= paths)
        self.assertTrue({(d, 10, 20) for d in (30, 60, 80)} <= paths)
        self.assertIn((60, 15, 20), paths)
        self.assertEqual(sum(p[1] for p in strokes["PATHS"]), 57)

    def test_wrong_host_appearance_order_and_cadence(self):
        check = strokes["receipt"]
        data, _ = fixture()
        check(data, "light", "smooth")
        for patch_data in (dict(changes=113), dict(dark=True), dict(phaseValues=[5000]*17)):
            with patch.dict(data, patch_data), self.assertRaises(ValueError):
                check(data, "light", "smooth")
        with patch.dict(data["events"][2], {"to": 230}), self.assertRaisesRegex(ValueError, "command"):
            check(data, "light", "smooth")
        data["events"][2]["times"][1] -= 10
        with self.assertRaisesRegex(ValueError, "timing"):
            check(data, "light", "smooth")

    def test_compact_measurement_rows_and_independent_final_capture(self):
        receipt, rows = fixture()
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / "timeline.json").write_text(json.dumps(receipt))
            Image.fromarray(rows).save(folder / "sections.png")
            still = np.zeros((682, 720, 3), dtype=np.uint8)
            still[-348, 160:560] = rows[-1]
            Image.fromarray(still).save(folder / "settled.png")
            run, record = strokes["recording"](folder, "light", "smooth")
            self.assertEqual(len(run.legs), 14)
            self.assertEqual(record["strokes"]["out-0"]["speed_pt_s"], 125)
            self.assertEqual(record["strokes"]["back-2"]["speed_pt_s"], 750)
            self.assertEqual(record["strokes"]["out-3"]["trough_pt"], 24)
            # A valid final image and complete host edits can coexist with
            # a missing presentation on the shortest stroke.
            step = receipt["events"][4]
            frames = np.array(receipt["frames_ms"])
            frozen = rows.copy()
            active = (frames >= step["times"][0]) & (frames < step["end"])
            frozen[active] = rows[np.flatnonzero(active)[-1]]
            Image.fromarray(frozen).save(folder / "sections.png")
            with self.assertRaisesRegex(ValueError, "Incomplete travel"):
                strokes["recording"](folder, "light", "smooth")
            Image.fromarray(rows).save(folder / "sections.png")
            Image.fromarray(np.roll(still, 2, axis=1)).save(folder / "settled.png")
            with self.assertRaisesRegex(ValueError, "independent still"):
                strokes["recording"](folder, "light", "smooth")

    def test_anchor_travel_and_recovery_on_their_own_commands(self):
        def trace(start, end):
            return SimpleNamespace(legs={"out-0": (start, end)}, center=np.zeros(6),
                                   times=np.array([0, start, end, end + 120, end + 360, end + 400]),
                                   width=np.array([26, 27, 28, 24, 26, 26]))
        ref, other = trace(500, 570), trace(620, 705)
        other.width[2] = 29
        self.assertEqual(strokes["compare"](ref, other)["out-0"],
                         dict(center_pt=0, moving_pt=0, braking_pt=1, recoil_pt=0))

    def test_holdout_requires_a_full_uninterrupted_recoil(self):
        events = {name: dict(start=100, last=200, end=600)
                  for name in ("slow", "fast", "out", "back", "return")}
        events["out"]["end"] = events["return"]["end"] = 220
        data = dict(frames=[[0, 0, 26], [600, 0, 26]], events=events)
        self.assertEqual(list(strokes["held_drags"](data, False).legs), ["slow", "fast", "back"])
        events["fast"]["end"] = 550
        with self.assertRaisesRegex(ValueError, "Insufficient hold"):
            strokes["held_drags"](data, False)


if __name__ == "__main__":
    unittest.main()
