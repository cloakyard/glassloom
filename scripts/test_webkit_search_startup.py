"""Exercise the offline Search comparison without a simulator or a server."""
from copy import deepcopy
import json
from pathlib import Path
import runpy
import shutil
import tempfile
import unittest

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


if __name__ == "__main__":
    unittest.main()
