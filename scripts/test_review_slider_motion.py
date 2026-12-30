"""Keep the offline motion review tied to the recorded pixels and clocks."""
import base64
import gzip
import io
import json
from pathlib import Path
import runpy
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

scripts = Path(__file__).resolve().parent
with patch.object(sys, "path", [str(scripts), *sys.path]):
    review = runpy.run_path(str(scripts / "review-slider-motion.py"))
archive = scripts.parent / "evidence/interaction/slider"


class MotionReviewTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)

    def test_archived_rows_and_centers_match_the_motion_grader(self):
        motion = review["motion"]
        folder = archive / "travel/first/light/smooth"
        run = motion["Recording"](folder, "light", compact=True)
        data = review["recording"](folder, "light", "smooth", False)
        frames = np.asarray(data["frames"])
        np.testing.assert_array_equal(frames, np.column_stack((run.times, run.center, run.width)))
        with Image.open(io.BytesIO(base64.b64decode(data["pixels"]))) as image:
            np.testing.assert_array_equal(np.asarray(image), run.frames[:, 32])

    def test_read_raw_captures_without_packing_or_overwriting_them(self):
        frames = np.zeros((2, 80, 400, 4), dtype=np.uint8)
        frames[1, 32, 50] = (10, 20, 30, 255)
        for name, payload in [("frames.bgra", frames.tobytes()), ("frames.bgra.gz", gzip.compress(frames))]:
            path = self.root / name
            path.write_bytes(payload)
            rows = review["measurement_rows"](self.root, 2)
            np.testing.assert_array_equal(rows[1, 50], [30, 20, 10])
            self.assertEqual(list(self.root.iterdir()), [path])
            self.assertEqual(path.read_bytes(), payload)
            path.unlink()

    def test_fast_grade_uses_raw_rows_even_with_stale_sidecars(self):
        frames = np.zeros((2, 80, 400, 4), dtype=np.uint8)
        frames[1, 32, 50] = (10, 20, 30, 255)
        for order in ("first", "reverse"):
            for theme in ("light", "dark"):
                folder = self.root / order / theme / "swiftui"
                folder.mkdir(parents=True)
                (folder / "timeline.json").write_text('{"frames_ms":[10,20]}')
                (folder / "frames.bgra").write_bytes(frames.tobytes())
                Image.new("RGB", (400, 2)).save(folder / "sections.png")
                Image.new("RGB", (10, 10)).save(folder / "settled.png")
        pack = review["motion"]["pack_rows"]
        raw = folder / "frames.bgra"
        raw.write_bytes(frames.tobytes()[:-1])
        with self.assertRaisesRegex(ValueError, "Frame length"):
            pack(self.root, ())
        self.assertFalse((self.root / "rows").exists())
        raw.write_bytes(frames.tobytes())
        out = pack(self.root, ()) / folder.relative_to(self.root)
        np.testing.assert_array_equal(review["measurement_rows"](out, 2), frames[:, 32, :, 2::-1])
        for name in ("timeline.json", "settled.png"):
            self.assertEqual((out / name).read_bytes(), (folder / name).read_bytes())
        self.assertEqual(raw.read_bytes(), frames.tobytes())
        self.assertFalse((folder / "frames.webp").exists())
        with self.assertRaises(FileExistsError):
            pack(self.root, ())

    def test_disallow_unpaired_reference_and_mismatched_schedule(self):
        directory = self.root / "first/light"
        for mode in ("smooth", "swiftui"):
            shutil.copytree(archive / "stepped/first/light" / mode, directory / mode)
            if mode == "smooth":
                with self.assertRaisesRegex(ValueError, "Missing paired"):
                    review["study"](self.root, True)
        seen = review["study"](self.root, True)["first/light"]
        self.assertEqual(set(seen), {"smooth", "swiftui"})
        with self.assertRaisesRegex(ValueError, "schedule"):
            review["recording"](directory / "smooth", "light", "smooth-double", True)
        file = directory / "smooth/timeline.json"
        record = json.loads(file.read_text())
        record["events"][2]["to"] += 1
        file.write_text(json.dumps(record))
        with self.assertRaisesRegex(ValueError, "command path"):
            review["study"](self.root, True)

    def test_first_observed_crossing_and_earliest_peak_without_interpolation(self):
        t = np.array([18, 25, 45, 52, 64])
        width = np.array([26, 26, 24, 21, 19])
        center = np.array([-3, -1, 7, 7, 4])
        event = dict(times=[20, 30, 40, 50], end=90, **{"from": 170, "to": 190})
        timing = review["timing"]
        self.assertEqual(timing("fast", event, t, width, center), 15)
        self.assertEqual(timing("back", event, t, width, center), 25)
        self.assertEqual(timing("release", event, t, width, center), 32)
        self.assertIsNone(timing("release", {**event, "end": 52}, t, width, center))

    def test_alternating_builds_use_one_reference_and_distinct_binaries(self):
        folder = scripts.parent/"evidence/interaction/apple-27/slider-pacing/paired"
        pairs = review["shared_reference"](folder, False)
        for key, prior in pairs["pairedPrior"].items():
            candidate = pairs["pairedCandidate"][key]
            self.assertIs(prior["swiftui"], candidate["swiftui"])
            self.assertNotEqual(prior["smooth-double"]["frames"], candidate["smooth-double"]["frames"])
        (self.root/"builds.json").write_text(json.dumps({"before": "x", "after": "x"}))
        with self.assertRaisesRegex(ValueError, "distinct probe"):
            review["shared_reference"](self.root, True)

    def test_catches_use_the_actual_down_time_and_the_minimum_in_the_visible_interval(self):
        folder = scripts.parent / "evidence/interaction/apple-27/slider-return/regrip"
        for style, mode in (("regrip", "smooth"), ("regrip-double", "smooth-double")):
            pairs = review["shared_reference"](folder, False, style)
            for key, prior in pairs["pairedPrior"].items():
                candidate = pairs["pairedCandidate"][key]
                self.assertIs(prior["swiftui"], candidate["swiftui"])
                trace = candidate[mode]
                self.assertEqual(len(trace["events"]), 6)
                recorded = json.loads((folder / style / key / "after/timeline.json").read_text())["events"]
                for i, event in enumerate(trace["events"].values()):
                    drop, catch = recorded[3 + 5*i:5 + 5*i]
                    self.assertEqual(event["start"], catch["times"][0])
                    self.assertEqual(event["gap"], event["start"] - drop["times"][0])
                    self.assertEqual(event["end"], event["start"] + 220)
                    frames = np.asarray(trace["frames"])
                    a, b = np.searchsorted(frames[:, 0], [drop["times"][0], event["end"]], side="right")
                    self.assertEqual(event["minimum"], frames[a-1:b, 2].min())

    def test_capture_metadata_is_inert_and_runs_share_an_os(self):
        label = "</script><script>unexpected()</script>"
        group = {"swiftui": {"os": label}, "smooth": {"os": label}}
        studies = {"stepped": {"prior": {"first/light": group}}}
        output = self.root / "review.html"
        review["write_report"](studies, output)
        page = output.read_text()
        self.assertNotIn(label, page)
        data = page.split('id="trace" type="application/json">', 1)[1].split("</script>", 1)[0]
        self.assertEqual(json.loads(data)["studies"], studies)
        group["swiftui"]["os"] = "different"
        with self.assertRaisesRegex(ValueError, "common OS"):
            review["write_report"](studies, output)


if __name__ == "__main__":
    unittest.main()
