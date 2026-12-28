"""Run with python3 -m unittest scripts.test_tablet_repeats."""
from contextlib import redirect_stdout
from copy import deepcopy
import csv
import io
import json
from pathlib import Path
import runpy
import shutil
import tempfile
import unittest

import numpy as np


check = runpy.run_path(str(Path(__file__).with_name("check-tablet-repeats.py")))
root = check["DEFAULT"]


class TabletLandingTests(unittest.TestCase):
    def test_first_leg_peaks_match_the_original_frames_and_submissions(self):
        # These reports cover only the opening leg. Their timestamps
        # start at the inferred press, not the detached button's exit.
        with (check["back"].DEFAULT / "pad/lens.csv").open() as file:
            rows = list(csv.DictReader(file))
        packages = set()
        for mode in ("trajectory", "hardware", "webgl"):
            report = json.loads((root.parent / f"landing/peaks/{mode}.json").read_text())
            packages.add(report["package"])
            opaque = mode == "trajectory"
            engines = ["chromium", "firefox", "webkit"] if opaque else ["chromium"]
            self.assertEqual([b["engine"] for b in report["browsers"]], engines)
            for browser in report["browsers"]:
                self.assertEqual([r["take"] for r in browser["runs"]], [1, 2])
                for run in browser["runs"]:
                    take = [r for r in rows if int(r["take"]) == run["take"]]
                    self.assertEqual(run["lift"], -float(take[1]["ms"]))
                    poses = [r for r in take[2:] if r["center"] and float(r["ms"]) <= 66.7]
                    samples = run["samples"][1:]
                    if not opaque:
                        samples = [[p["time"], p["lens"][0], p["lens"][2]] for p in samples]
                    self.assertEqual([p[0] for p in samples],
                                     [round(float(p["ms"])+run["lift"], 2) for p in poses])
                    for i, key in enumerate(("center", "width"), 1):
                        errors = [s[i]-float(p[key]) for s, p in zip(samples, poses, strict=True)]
                        j = int(np.argmax(np.abs(errors)))
                        peak = run[key]["peak"]
                        self.assertEqual(peak["frame"], int(poses[j]["frame"]))
                        self.assertEqual(peak["native"], float(poses[j][key]))
                        self.assertEqual(peak["web"], samples[j][i])
                        self.assertEqual(peak["fromDownMs"], samples[j][0])
                        self.assertEqual(peak["fromLiftMs"], float(poses[j]["ms"]))
                        self.assertAlmostEqual(peak["delta"], errors[j])
                        self.assertAlmostEqual(run[key]["max"], abs(errors[j]))
                        self.assertAlmostEqual(run[key]["mae"], np.mean(np.abs(errors)), delta=.011)
        self.assertEqual(len(packages), 1)

    def check_report(self, path, mode, takes):
        report = json.loads(path.read_text())
        opaque = mode == "opaque"
        columns = ["ms", "center", "width", "opacity"] if opaque else check["COLUMNS"]
        self.assertEqual(report.get("columns"), columns)
        engines = ["chromium", "firefox", "webkit"] if opaque else ["chromium"]
        self.assertEqual([b["engine"] for b in report["browsers"]], engines)
        for browser in report["browsers"]:
            for run, take in zip(browser["runs"], takes, strict=True):
                samples = run["samples"]
                if opaque:
                    self.assertNotIn("adapter", run)
                    self.assertTrue(all(w > 0 and 0 < a <= 1 for _, _, w, a in samples))
                    web = [(x, w) for _, x, w, _ in samples]
                    self.assertEqual((web[0], web[-1]), ((531.5, 49), (304.5, 81)))
                else:
                    if mode == "hardware":
                        self.assertIs(run["adapter"]["isFallbackAdapter"], False)
                    else:
                        self.assertTrue(run["adapter"]["renderer"])
                    web = check["visible_shapes"](samples)
                check["compare_tap"](path, run, take, web, early_score=False)
        return report["package"]

    def test_all_landing_reports_cover_the_original_two_taps(self):
        # The original landing study uses a different SwiftUI movie from
        # the repeats. A phone Search edge report can have the same build
        # and browsers as a tablet fallback, so check the actual columns
        # and reconstruct each score from the iPad poses.
        with (check["back"].DEFAULT / "pad/lens.csv").open() as file:
            rows = list(csv.DictReader(file))
        takes = [[row for row in rows if int(row["take"]) == t][1:] for t in (1, 2)]
        folder = root.parent / "landing"
        modes = ("opaque", "hardware", "webgl")
        prefixes = {p.stem.removesuffix(mode) for mode in modes for p in folder.glob(f"*{mode}.json")}
        self.assertTrue({"before-", "", "revised-"} <= prefixes)
        for prefix in sorted(prefixes):
            packages = set()
            for mode in modes:
                path = folder / f"{prefix}{mode}.json"
                with self.subTest(path=path.name):
                    packages.add(self.check_report(path, mode, takes))
            self.assertEqual(len(packages), 1)


class TabletRepeatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with redirect_stdout(io.StringIO()):
            cls.recordings = {root / name: check["native"](root / name, None)
                              for name in ("one", "two", "clock")}
            cls.scores = check["summarize"](cls.recordings, "candidate")

    def test_four_taps_exclude_the_instrumented_recording_and_all_holds(self):
        widths = self.scores["crossing width"]
        self.assertEqual(widths.shape, (4, 8))
        self.assertAlmostEqual(widths.mean(), 5.61, places=2)
        self.assertAlmostEqual(widths.max(), 11.22, places=2)
        self.assertEqual(len(self.scores["early center"]), 39)
        self.assertEqual(len(self.scores["landing center"]), 152)

    def test_independent_taps_after_the_motion_change(self):
        # Keep these separate from the four taps that informed the curve.
        folder = root / "fresh"
        with redirect_stdout(io.StringIO()):
            data = {folder: check["native"](folder, None)}
            before = check["summarize"](data, "candidate")
            after = check["summarize"](data, "transit")
        check["check_regression"](before, after)
        widths = after["crossing width"]
        self.assertEqual(widths.shape, (2, 8))
        self.assertLess(widths.mean(), 1.2)
        self.assertLess(widths.max(), 4)

    def test_offline_viewer_matches_verified_taps_and_preserves_missing_edges(self):
        with tempfile.TemporaryDirectory() as directory, redirect_stdout(io.StringIO()):
            output = Path(directory) / "study.html"
            check["write_viewer"](output, root, "transit")
            html = output.read_text()
        self.assertNotIn("/*study*/", html)
        payload = html.split("const {records,packages}=", 1)[1].split(";\n", 1)[0]
        data = json.loads(payload)
        self.assertEqual(len(set(data["packages"])), 2)
        records = data["records"]
        self.assertEqual([r["source"] for r in records], ["one", "one", "two", "two", "fresh", "fresh"])
        frames = [f for r in records for f in r["frames"]]
        self.assertEqual(len(frames), 308)
        self.assertEqual(sum(f[3] is None for f in frames), 31)
        rows = [p for r in records for p in r["positions"]]
        self.assertEqual(len(rows), 48)
        for col, expected in ((5, 5.84), (7, .88)):
            self.assertAlmostEqual(np.mean([abs(p[col]-p[3]) for p in rows]), expected, places=2)

    def test_extra_package_needs_all_three_recordings_and_one_build(self):
        with tempfile.TemporaryDirectory() as directory, redirect_stdout(io.StringIO()):
            path = Path(directory)
            for folder in self.recordings:
                shutil.copyfile(folder / "candidate.json", path / f"{folder.name}.json")
            result = check["summarize"](self.recordings, path)
            check["check_regression"](self.scores, result)
            shutil.copyfile(root / "clock/baseline.json", path / "clock.json")
            with self.assertRaisesRegex(ValueError, "Inconsistent replay packages"):
                check["summarize"](self.recordings, path)
            (path / "clock.json").unlink()
            with self.assertRaises(FileNotFoundError):
                check["summarize"](self.recordings, path)

    def test_first_crossing_uses_last_repeated_pose_and_never_extrapolates(self):
        track = [(380, 70), (380, 72), (360, 80), (380, 82), (360, 88)]
        self.assertEqual(check["first_width"](track, 370), 76)
        with self.assertRaisesRegex(ValueError, "Missing center crossing"):
            check["first_width"](track, 350)

    def test_tap_and_hold_order(self):
        for durations in ([0, 60, 300], [60, 60, 60], [60, 300, 60], [300, 60, 60]):
            with self.subTest(durations=durations), self.assertRaisesRegex(ValueError, "two taps"):
                check["check_contacts"](durations)

    def test_wrong_trace_missing_tap_and_altered_scores(self):
        original = json.loads((root / "one/candidate.json").read_text())
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "recording.json"
            for case in ("columns", "missing tap", "time", "full", "early", "landing"):
                report = deepcopy(original)
                runs = report["browsers"][0]["runs"]
                if case == "columns":
                    report["columns"] = ["ms", "center", "width", "opacity"]
                elif case == "missing tap":
                    runs.pop()
                elif case == "time":
                    runs[0]["samples"][1][0] += 1
                else:
                    runs[0][case]["width"]["mae"] += 1
                path.write_text(json.dumps(report))
                with self.subTest(case=case), self.assertRaises(ValueError):
                    check["replay"](path, self.recordings[root / "one"])

    def test_missing_geometry_and_unsubmitted_movement(self):
        report = json.loads((root / "one/candidate.json").read_text())
        original = report["browsers"][0]["runs"][0]["samples"]
        for index, change in ((0, {4: None}), (1, {1: float("nan")}), (1, {7: 0}),
                              (1, {3: 0, 6: 0}), (-1, {4: 300, 7: 1})):
            samples = deepcopy(original)
            for column, value in change.items():
                samples[index][column] = value
            with self.subTest(index=index, change=change), self.assertRaises(ValueError):
                check["visible_shapes"](samples)

    def test_plate_only_and_interrupted_handoffs_cannot_stand_in_for_a_clean_tap(self):
        start = [-60, None, None, None, 531.5, 49, 1, 1]
        lens = [0, 350, 82, 1, 350, 81, 1, 1]
        end = [650, None, None, None, 304.5, 81, 1, 1]
        self.assertEqual(check["visible_shapes"]([start, lens, end])[1], (350, 82))
        for samples in ([start, end], [start, lens, end, lens, end]):
            with self.assertRaisesRegex(ValueError, "raised lens"):
                check["visible_shapes"](samples)

    def test_travel_and_landing_regressions_are_independent(self):
        for name, values in self.scores.items():
            worse = values.copy()
            worse.flat[values.argmax()] += .1
            with self.subTest(metric=name), self.assertRaisesRegex(ValueError, name):
                check["check_regression"](self.scores, self.scores | {name: worse})
        widths = self.scores["crossing width"]
        worse = np.zeros_like(widths)
        worse[0] = widths[0] + .5
        with self.assertRaisesRegex(ValueError, "single tap"):
            check["check_regression"](self.scores, self.scores | {"crossing width": worse})


class TabletDragTests(unittest.TestCase):
    def test_timed_take_preserves_crop_indices_and_uses_app_receipts(self):
        drag = runpy.run_path(str(Path(__file__).with_name("check-tablet-drag.py")))
        source = drag["NATIVE"] / "timed/one"
        with (source / "lens.csv").open() as f:
            crops = list(csv.DictReader(f))
        # The second gesture starts partway through the strip. Neither idle
        # crop belongs to it, and no sampled frame needs to coincide with lift.
        rows, start, turn, lift, contacts = drag["native_take"](source, 2, True)
        trace = json.loads((source / "replay.json").read_text())[1]
        self.assertEqual((start, lift), (contacts[1][0], contacts[-1][0]))
        self.assertNotEqual(lift, contacts[-1][3])  # UITouch has a separate clock.
        self.assertEqual(turn, next(b[0] for a, b in zip(contacts, contacts[1:]) if b[1] < a[1]))
        for (crop, row), (frame, time, _, _) in zip(rows, trace["frames"], strict=True):
            self.assertEqual(int(crops[crop]["frame"]), frame)
            self.assertAlmostEqual(row["ms"], time-lift, delta=.00501)
        self.assertEqual(drag["milliseconds"](-1.125), -1.13)

    def test_timed_trace_rejects_mismatched_clock_or_native_crop(self):
        drag = runpy.run_path(str(Path(__file__).with_name("check-tablet-drag.py")))
        source = drag["NATIVE"] / "timed/one"
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            shutil.copy(source / "lens.csv", target)
            for field in ("receipt", "frame", "time", "contour"):
                replay = json.loads((source / "replay.json").read_text())
                take = replay[0]
                if field == "receipt":
                    take["contacts"][1][0] = 0
                elif field == "frame":
                    take["frames"][0][0] += 1
                elif field == "time":
                    take["frames"][1][1] = take["frames"][0][1]
                else:
                    take["frames"][-1][3] += 1
                (target / "replay.json").write_text(json.dumps(replay))
                with self.subTest(field=field), self.assertRaises(ValueError):
                    drag["native_take"](target, 1, True)

    def test_mutated_turns_cannot_pass(self):
        drag = runpy.run_path(str(Path(__file__).with_name("check-tablet-drag.py")))
        folder = drag["WEB"]
        original = json.loads((folder / "webgpu.json").read_text())
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            shutil.copy(folder / "webgl.json", target)
            for field in ("columns", "clock", "draw", "turn", "rest", "summary", "fallback"):
                data = deepcopy(original)
                run = data["browsers"][0]["runs"][1]
                if field == "columns":
                    data["columns"].reverse()
                elif field == "clock":
                    run["samples"][1][0] += 1
                elif field == "draw":
                    run["samples"][1][-1] = 0
                elif field == "turn":
                    run["repeat"] = True
                elif field == "rest":
                    run["rest"][0] = 304.5
                elif field == "summary":
                    run["reverse"]["width"]["mae"] = 0
                elif field == "fallback":
                    run["adapter"]["isFallbackAdapter"] = True
                (target / "webgpu.json").write_text(json.dumps(data))
                with self.subTest(field=field), self.assertRaises(ValueError):
                    drag["audit"](target, None)

    def test_opaque_drag_reaches_the_same_destination(self):
        folder = root.parent / "drag"
        reports = json.loads((folder / "opaque.json").read_text())
        gpu = json.loads((folder / "webgpu.json").read_text())
        self.assertEqual(reports["package"], gpu["package"])
        self.assertEqual(reports["columns"], ["ms", "center", "width", "opacity"])
        self.assertCountEqual([b["engine"] for b in reports["browsers"]], ["chromium", "webkit", "firefox"])
        for browser in reports["browsers"]:
            for run, other in zip(browser["runs"], gpu["browsers"][0]["runs"], strict=True):
                for key in ("repeat", "take", "lift", "rest"):
                    self.assertEqual(run[key], other[key])
                self.assertTrue(all(w > 0 and 0 < a <= 1 for _, _, w, a in run["samples"]))
                self.assertEqual([r[0] for r in run["samples"]], [r[0] for r in other["samples"]])
                self.assertEqual(run["samples"][-1][1:], [385.5, 81, 1])


if __name__ == "__main__":
    unittest.main()
