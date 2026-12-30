"""Exercise the offline Search comparison without a simulator or a server."""
from copy import deepcopy
import json
from pathlib import Path
import runpy
import shutil
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

grader = runpy.run_path(str(Path(__file__).with_name("compare-webkit-search-startup.py")))
check = grader["check"]
read = grader["read"]
traces = check["ROOT"] / "evidence/interaction/convergence/search-mobile/compact/controls/after"


def write(folder, name, value):
    (folder / f"{name}.json").write_text(json.dumps(value))


class SearchStartup(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        # Synthetic pairs for input validation only. Use the real opaque-start
        # strips and old timings, with fixture metadata and default HTTP receipts.
        for model, (name, *_) in grader["MODELS"].items():
            folder = self.root / name
            shutil.copytree(grader["REFERENCE"] / ("search-" + name), folder)
            frames = read(folder, "frames")
            startup = read(traces / model, "startup")
            startup.update({k: v for k, v in frames.items() if k != "frames"})
            write(folder, "startup", startup)
            write(folder, "assets", dict(cache="default", delayMs=0, glslDelayMs=0,
                                         responses=dict(module=[200], glsl=[200, 304], shader=[200, 200])))
        self.phone, self.pad = self.root / "phone", self.root / "pad"

    def test_xctest_snapshot_windows_preserve_the_pixel_result(self):
        startup = read(self.phone, "startup")
        frames = read(self.phone, "frames")
        trace = startup["expansion"]["trace"]
        live = trace["origin"] + trace["marks"]["live"]
        spans = {key: [live + i*1000 - 30, live + i*1000 + 20]
                 for i, key in enumerate(frames["frames"])}
        windows = check["snapshot_windows"](spans, frames["frames"], startup)
        self.assertEqual(windows["start"]["relativeToLiveMs"], [-30, 20])
        startup["snapshots"] = windows
        write(self.phone, "startup", startup)
        grader["timings"](self.phone, frames)
        self.assertFalse(grader["samples"](self.phone, frames)[0]["matched"])
        windows["start"]["relativeToLiveMs"][0] += 1
        write(self.phone, "startup", startup)
        with self.assertRaisesRegex(ValueError, "Inconsistent screenshot offsets"):
            grader["timings"](self.phone, frames)

    def test_snapshot_bounds_belong_to_the_correct_visit_and_tap(self):
        launch = read(self.phone, "startup")
        trace = launch["expansion"]["trace"]
        tap = trace["origin"] + trace["marks"]["pointerdown"]
        end = launch["submission"]["trace"]["origin"]
        spans = dict(start=[tap-9, tap-2], selected=[tap+2, tap+8], returned=[tap+10, end-1])
        check["snapshot_windows"](spans, spans, launch)
        for bad in [None, {}, {**spans, "extra": [tap,tap]}, dict(spans, start=[True,tap]),
                    dict(spans, start=[tap-2, tap-5]), dict(spans, start=[tap+2, tap+2]),
                    dict(spans, selected=[tap-2,tap]), dict(spans, returned=[tap+5, tap+6]),
                    dict(spans, returned=[tap+9, end])]:
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "screenshot"):
                check["snapshot_windows"](bad, spans, launch)

    def test_opaque_start_is_distinct_from_whether_touch_precedes_live(self):
        startup = read(self.phone, "startup")
        visit = startup["expansion"]
        marks = visit["trace"]["marks"]
        marks["pointerdown"] = marks["live"] - 5
        visit["intervals"] = check["startup_metrics"](visit["trace"])
        write(self.phone, "startup", startup)
        phone, pad = grader["grade"]([self.phone, self.pad])
        self.assertEqual([phone["identicalRectangles"], pad["identicalRectangles"]], [25, 24])
        for result in [phone, pad]:
            self.assertEqual(result["submitted"], "Lake Cove")
            self.assertFalse(result["expansionRest"]["profiled"]["matched"])
            self.assertTrue(result["expansionRest"]["profiled"]["samples"]["start"]["fallbackColor"])
            self.assertGreater(result["pageMsAndCallbackCounts"]["submission"]["downMinusLive"], 0)
        self.assertEqual(phone["pageMsAndCallbackCounts"]["expansion"]["downMinusLive"], -5)
        self.assertGreater(pad["pageMsAndCallbackCounts"]["expansion"]["downMinusLive"], 0)

    def test_metadata_geometry_order_and_submission(self):
        original = read(self.pad, "frames")
        stale, moved, reordered = (deepcopy(original) for _ in range(3))
        stale["sha256"]["explore.mjs"] = "stale"
        moved["frames"]["outside"]["empty"][0] += 1
        reordered["frames"]["selected"] = reordered["frames"].pop("selected")
        for frames in ({**original, "submitted": "North Pier"}, stale, moved, reordered):
            write(self.pad, "frames", frames)
            with self.assertRaisesRegex(ValueError, "XCTest bounds"):
                grader["compare"](self.pad)

    def test_identical_wrong_start_and_return_are_not_a_match(self):
        frames = read(self.phone, "frames")
        with Image.open(self.phone / "controls.webp") as strip:
            Image.new("RGB", strip.size, "black").save(self.phone / "controls.webp", lossless=True)
        with self.assertRaisesRegex(ValueError, "rest.json"):
            grader["compare"](self.phone)
        rest = check["resting_search"](self.phone, frames, from_strip=True)
        self.assertTrue(rest["matched"])
        write(self.phone, "rest", rest)
        with self.assertRaisesRegex(ValueError, "non-fallback reference"):
            grader["compare"](self.phone)

    def test_wrong_typed_face_cannot_hide_behind_a_correct_return(self):
        path = self.pad / "controls.webp"
        with Image.open(path) as source:
            strip = source.convert("RGB")
        top = 3 * 96 * 2
        strip.paste((247, 248, 250), (0, top, strip.width, top + 96 * 2))
        strip.save(path, lossless=True)
        with self.assertRaisesRegex(ValueError, "Typed field"):
            grader["compare"](self.pad)

    def test_delayed_cached_and_failed_requests(self):
        original = read(self.phone, "assets")
        for change in (dict(delayMs=300), dict(glslDelayMs=30), dict(cache="fresh"),
                       dict(responses={**original["responses"], "module": [404]})):
            write(self.phone, "assets", {**original, **change})
            with self.assertRaisesRegex(ValueError, "asset requests"):
                grader["timings"](self.phone, read(self.phone, "frames"))

    def test_early_selection_requires_actual_delay_and_selection_before_response(self):
        verify = grader["verify_early_selection"]
        marks = dict(pointerdown=1200, pointerup=1280, selected=1500, live=4300)
        verify(dict(glsl=[200, 3200], marks=marks))
        with self.assertRaisesRegex(ValueError, "three-second"):
            verify(dict(glsl=[200, 210], marks=marks))
        for changed in (dict(pointerdown=100), dict(pointerup=1501), dict(selected=3200), dict(selected=3300)):
            with self.subTest(changed=changed), self.assertRaisesRegex(ValueError, "response is pending"):
                verify(dict(glsl=[200, 3200], marks={**marks, **changed}))

        # An edited server receipt cannot turn a normal trace into the delayed trial.
        assets = read(self.phone, "assets")
        write(self.phone, "assets", {**assets, "glslDelayMs": 3000})
        with self.assertRaisesRegex(ValueError, "three-second"):
            grader["timings"](self.phone, read(self.phone, "frames"), delayed=True)

    def test_mixed_package_recomputed_intervals_and_separate_visits(self):
        frames = read(self.phone, "frames")
        original = read(self.phone, "startup")
        stale, reused = deepcopy(original), deepcopy(original)
        stale["submission"]["intervals"]["frameCheck"] += 1
        reused["submission"]["trace"]["origin"] = original["expansion"]["trace"]["origin"]
        for error, startup in (("metadata", {**original, "package": "other"}),
                               ("intervals", stale), ("separate", reused)):
            write(self.phone, "startup", startup)
            with self.assertRaisesRegex(ValueError, error):
                grader["timings"](self.phone, frames)

    def test_raw_traces_and_repeated_profile(self):
        startup = read(self.phone, "startup")
        for visit in grader["VISITS"]:
            (self.phone / f"{visit}-test.trace").write_text(json.dumps(startup[visit]["trace"]))
        with self.assertRaisesRegex(ValueError, "Reused navigation"):
            grader["grade"]([self.phone, self.phone])
        startup["submission"]["trace"]["origin"] += 1
        write(self.phone, "startup", startup)
        with self.assertRaisesRegex(ValueError, "Raw launch traces"):
            grader["compare"](self.phone)


class LocalStartupViewer(unittest.TestCase):
    def test_program_waits_and_callback_timestamps(self):
        viewer = runpy.run_path(str(Path(__file__).with_name("view-webkit-startup.py")))
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        launch = traces.parents[1] / "launch"
        roots = [root / "before", root / "trial"]
        for folder in roots:
            shutil.copytree(launch / folder.name, folder)
        phone = roots[0] / "iPhone-17"
        profile = read(phone, "startup")
        profile["comment"] = "</script><script>unexpected()"
        write(phone, "startup", profile)
        output, report = root / "view.html", root / "report.json"
        with patch("sys.argv", ["viewer", str(output), "--report", str(report),
                                "--before", str(roots[0]), "--after", str(roots[1])]):
            viewer["main"]()
        self.assertEqual(output.read_text().count("</script>"), 1)
        phone_report = read(root, "report")["devices"]["phone"]
        for side, folder in zip(("before", "after"), roots):
            self.assertEqual(phone_report["restSamples"][side], read(folder / "iPhone-17", "rest")["samples"])
        data = phone_report["expansion"]["observed"]
        self.assertEqual(data["before"]["maxCallbackGap"], dict(start=693, end=1136, duration=443))
        self.assertEqual([row["interactiveToArtContext"] for row in data.values()], [309, 2])
        self.assertEqual([p["firstPollToReady"] for p in data["before"]["programs"]], [1647, 0])
        pairs = {d: [viewer["read"](p, d) for p in roots] for d in viewer["DEVICES"]}
        box = pairs["phone"][0]["frames"]["start"]["window"]
        box[2] = -1
        with self.assertRaisesRegex(ValueError, "bounds"):
            viewer["inspect_local"](pairs, roots)
        box[2] = 402
        with self.assertRaisesRegex(ValueError, "Reused"):
            viewer["inspect_local"]({d: [pair[0], pair[0]] for d, pair in pairs.items()}, [roots[0]]*2)
        write(phone, "assets", dict(read(phone, "assets"), delayMs=500))
        with self.assertRaisesRegex(ValueError, "asset requests"):
            viewer["inspect_local"](pairs, roots)


class DockStartup(unittest.TestCase):
    def test_comparison_and_repeat_use_the_measured_builds(self):
        study = traces.parents[1] / "dock"
        compare = runpy.run_path(str(Path(__file__).with_name("compare-coast-latency.py")))["compare"]
        timing = compare(study / "forward.jsonl", study / "reverse.jsonl")
        self.assertEqual(timing, read(study, "timing"))
        self.assertEqual(timing["versions"], read(study, "crops")["versions"])
        self.assertEqual(timing["versions"][1], read(study, "pixels")["build"])
        for model in grader["MODELS"]:
            rotation = read(study / "after" / model, "rotation")
            check["check_rotation"](rotation)
            for run in (study, study / "repeat"):
                for side, package in zip(("before", "after"), timing["versions"]):
                    folder = run / side / model
                    layout = read(folder, "frames")
                    self.assertEqual(layout["package"], package)
                    if side == "after":
                        self.assertEqual(rotation["package"], package)
                        self.assertEqual(rotation["sha256"], layout["sha256"])
                    rest, _ = grader["samples"](folder, layout)
                    # Both recorded phone misses preceded successful taps.
                    # Never infer the displayed color from the tap timestamp.
                    miss = model == "iPhone-17" and side == "after"
                    self.assertEqual(rest["samples"]["start"]["fallbackColor"], miss)
                    self.assertFalse(rest["samples"]["returned"]["fallbackColor"])
                    self.assertEqual(rest["matched"], not miss)
                    if miss:
                        trace = read(folder, "startup")
                        self.assertGreater(trace["expansion"]["intervals"]["downMinusLive"], 0)
                        self.assertLess(trace["snapshots"]["start"]["relativeToLiveMs"][0], 0)


class EagerSubmission(unittest.TestCase):
    study = traces.parents[1] / "immediate"

    def test_same_build_for_startup_crops_and_interrupted_holds(self):
        compare = runpy.run_path(str(Path(__file__).with_name("compare-coast-latency.py")))["compare"]
        for folder in (self.study, self.study / "isolated"):
            result = compare(folder / "forward.jsonl", folder / "reverse.jsonl")
            self.assertEqual(result, read(folder, "timing"))
        before, after = read(self.study, "timing")["versions"]
        self.assertEqual(before, result["versions"][0])
        self.assertNotEqual(after, result["versions"][1])
        crops = runpy.run_path(str(self.study / "crops.py"))["verify"](self.study)
        self.assertEqual(crops["versions"], [before, after])
        # The first solid tablet image differed by a single code value.
        # Keep the miss visible, even though all live images were identical.
        changed = {(run, key): (pair["changed"], pair["peak"])
                   for run, pairs in crops["runs"].items() for key, pair in pairs.items() if pair["changed"]}
        self.assertEqual(changed, {("crops", "gl/820-dark-before"): (403, 1)})
        pixels = read(self.study, "pixels")
        self.assertEqual((pixels["build"], pixels["cases"]), (after, 144))
        self.assertEqual(pixels["matchedPixels"], dict(general=4838400, controls=4838400))
        holds = read(self.study, "holds")["results"]
        self.assertEqual([row["backend"] for row in holds], ["WebGPU", "WebGL 2"])
        for row in holds:
            self.assertEqual(row["package"], after)
            self.assertEqual(row["interruptions"], [
                dict(reducedMotion=motion, cancel="Search", movingOnRegrip=motion == "no-preference",
                     commits=["route"], focus="route") for motion in ("no-preference", "reduce")])

    def test_mouse_followup_checks_rendered_previews_on_the_timed_build(self):
        folder = self.study / "previews"
        load = runpy.run_path(str(Path(__file__).with_name("view-tab-preview.py")))["load"]
        compare = runpy.run_path(str(Path(__file__).with_name("compare-coast-latency.py")))["compare"]
        timing = compare(folder / "forward.jsonl", folder / "reverse.jsonl")
        self.assertEqual(timing, read(folder, "timing"))
        for index, side in enumerate(("before", "after")):
            report, _ = load(folder / side, index == 0)
            self.assertEqual(report["version"], timing["versions"][index])
            self.assertEqual(report["browser"], timing["browser"])
        for model, (device, _, _, count) in grader["MODELS"].items():
            comparison = read(folder, "comparison")["devices"][device]
            self.assertEqual(comparison["packages"], timing["versions"])
            self.assertEqual(comparison["rectangles"], [count, count])
            self.assertEqual(comparison["changedControls"], {})
            layout = read(folder / model, "frames")
            self.assertEqual(layout["package"], report["version"])
            rest, _ = grader["samples"](folder / model, layout)
            self.assertTrue(rest["matched"])
        for replay in read(folder, "holds")["results"]:
            self.assertEqual(replay["package"], report["version"])

    def test_cold_openings_and_rotations_use_the_compared_builds(self):
        versions = read(self.study, "timing")["versions"]
        for model, (device, _, _, count) in grader["MODELS"].items():
            rotation = read(self.study / "after" / model, "rotation")
            check["check_rotation"](rotation)
            self.assertEqual(rotation["package"], versions[1])
            for run in (self.study, self.study / "repeat"):
                report = read(run, "comparison")["devices"][device]
                self.assertEqual(report["packages"], versions)
                self.assertEqual(report["rectangles"], [count, count])
                self.assertEqual(report["changedControls"], {})
                for index, side in enumerate(("before", "after")):
                    folder = run / side / model
                    layout = read(folder, "frames")
                    self.assertEqual(layout["package"], versions[index])
                    if side == "after":
                        self.assertEqual(rotation["sha256"], layout["sha256"])
                    rest, _ = grader["samples"](folder, layout)
                    self.assertEqual(report["restMatched"][index], rest["matched"])
                    self.assertFalse(rest["samples"]["returned"]["fallbackColor"])


class WebGPUSubmission(unittest.TestCase):
    def test_order_reversal_and_recorded_medians(self):
        archive = traces.parents[1] / "ready"
        compare = runpy.run_path(str(Path(__file__).with_name("compare-coast-latency.py")))["compare"]
        forward, reverse = (archive / name for name in ("forward.jsonl", "reverse.jsonl"))
        summary = compare(forward, reverse)
        self.assertEqual(summary, read(archive, "timing"))
        self.assertEqual(summary["versions"], read(archive, "comparison")["devices"]["phone"]["packages"])
        with self.assertRaisesRegex(ValueError, "reversed"):
            compare(forward, forward)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "invalid.jsonl"
            for error, key, value in (("rendering device", "browser", "other build"),
                                       ("rendering device", "hardware", "another GPU"),
                                       ("complete pairs", "pairs", [])):
                rows = [json.loads(line) for line in reverse.read_text().splitlines()]
                rows[0][key] = value
                path.write_text("".join(json.dumps(row) + "\n" for row in rows))
                with self.assertRaisesRegex(ValueError, error):
                    compare(forward, path)

    def test_same_package_retains_both_solid_openings_and_rotation(self):
        root = traces.parents[1] / "snapshots"
        versions = set()
        for model in grader["MODELS"]:
            for take in ("before", "after"):
                folder = root / take / model
                layout = read(folder, "frames")
                versions.add((layout["package"], tuple(sorted(layout["sha256"].items()))))
                grader["timings"](folder, layout)
                rest, _ = grader["samples"](folder, layout)
                missed = (take == "before") == (model == "iPhone-17")
                self.assertEqual(rest["matched"], not missed)
                self.assertEqual(rest["samples"]["start"]["fallbackColor"], missed)
                self.assertFalse(rest["samples"]["returned"]["fallbackColor"])
                if take == "before":
                    rotation = read(folder, "rotation")
                    check["check_rotation"](rotation)
                    self.assertEqual(rotation["package"], layout["package"])
                    self.assertEqual(rotation["sha256"], layout["sha256"])
                else:
                    window = read(folder, "startup")["snapshots"]["start"]["relativeToLiveMs"]
                    if missed:
                        self.assertLess(window[1], 0)
                    else:
                        self.assertGreater(window[0], 0)
        self.assertEqual(len(versions), 1)

    def test_retained_first_display_miss(self):
        archive = traces.parents[1] / "ready"
        for run in ("before", "after"):
            for device in ("iPhone-17", "iPad-A16"):
                root = archive / run / device
                layout = read(root, "frames")
                saved = read(root, "rest")
                self.assertEqual(check["resting_search"](root, layout, from_strip=True), saved)
                self.assertEqual(saved["matched"], (run, device) != ("before", "iPhone-17"))
                for visit in ("expansion", "submission"):
                    trace = read(root, "startup")[visit]["trace"]
                    glass, _ = check["program_observations"](trace)
                    self.assertIn("flushBusy", glass)
                    self.assertIn("flushToSecondPoll", glass)


if __name__ == "__main__":
    unittest.main()
