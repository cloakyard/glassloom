"""Reject stale screenshots, stale preferences, disappearing ink and frozen live plates."""

import csv
import json
import runpy
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

STUDY = runpy.run_path(str(Path(__file__).with_name("verify-material-motion.py")))
ROOT = STUDY["ROOT"]


class MaterialReversal(unittest.TestCase):
    def setUp(self):
        self.shots = np.zeros((2, 2, len(STUDY["SCENES"]), 8, 2, 5, 1, 3), np.uint8)
        self.shots[:] = np.array([10, 9, 8, 7, 6, 5, 6, 7])[:, None, None, None, None]

    def test_signed_steps_do_not_wrap_or_cross_between_scenes(self):
        self.shots[0, :, 1, :, 0] -= 1
        self.shots[0, :, 0, :, 0] += 1
        report = STUDY["reversal_metrics"](self.shots)
        self.assertEqual(report["maxSignedChangeDifference"], 0)
        self.assertEqual(report["movingSteps"], 700)
        self.assertEqual(report["darkUltraThickBrickRange"], [5, 5])
        self.shots[0, 0, 1, 1, 0] += 2
        self.assertEqual(STUDY["reversal_metrics"](self.shots)["maxSignedChangeDifference"], 2)

    def test_one_stale_return_or_frozen_step(self):
        self.shots[0, 1, 3, 6, 1, -1] += 1
        with self.assertRaisesRegex(AssertionError, "return pixels"):
            STUDY["reversal_metrics"](self.shots)
        self.shots[0, 1, 3, 4, 1, -1] += 1
        with self.assertRaisesRegex(AssertionError, "frozen live step"):
            STUDY["reversal_metrics"](self.shots)

    def test_two_level_renderer_mismatch(self):
        self.shots[0, 0, 0, 0] += 2
        with self.assertRaisesRegex(AssertionError, "sample mismatch"):
            STUDY["reversal_metrics"](self.shots)

    def test_backdrop_checks_each_plate_beyond_the_top_strip(self):
        check = STUDY["check_backdrop"]
        source = np.zeros((160, 1600, 3), np.uint8)
        face = source.copy()
        face[:8, :128] = 255  # draw counter
        face[16:144, 16:304] = 255  # glass
        check(source, face, "Web")
        for cell in range(5):
            for y, x in ((8, 160), (146, 160), (80, 13), (80, 306)):
                pixel = face[y, cell * 320 + x]
                pixel[1] = 2
                with self.assertRaises(AssertionError):
                    check(source, face, "Web")
                check(source, face, "SwiftUI", tolerance=2)
                pixel[1] = 255
                with self.assertRaises(AssertionError):
                    check(source, face, "SwiftUI", tolerance=2)
                pixel[1] = 0

    def test_plate_regions_separate_curved_rim_from_face_and_frame_counter(self):
        masks = STUDY["plate_regions"]()
        rim, face = masks["rim"], masks["interior"]
        self.assertFalse((rim & face).any())
        self.assertEqual(rim.sum((1, 2)).tolist(), [2327, 3060, 3060, 3060, 3060])
        self.assertFalse(rim[0, 16, 64])  # within reach of the changing stamp
        self.assertTrue(rim[1, 16:20, 64].all() and face[1, 20, 64])
        self.assertFalse((rim | face)[1, 16, 16])
        self.assertTrue(rim[1, 26, 26] and face[1, 30, 30])
        self.assertEqual(masks["center"].sum(), 5 * 128 * 80)

    def test_rim_motion_preserves_direction_and_rejects_a_bad_return(self):
        measure = STUDY["region_motion"]
        masks = np.ones((1, 1, 2), bool)
        frames = np.zeros((8, 5, 1, 1, 2, 3), np.uint8)
        frames[::2, 0] = frames[::2, 2::2] = frames[1::2, 1::2] = 255
        protected, default = measure(frames, masks)
        self.assertEqual(protected, dict(rgb=[255], signedStep=[510]))
        self.assertEqual(default, dict(rgb=[0], signedStep=[0]))
        frames[7, 2, 0, 0, 1, 2] = 1
        with self.assertRaisesRegex(AssertionError, "renderer divergence"):
            measure(frames, masks)
        frames[7, 4, 0, 0, 1, 2] = 1
        with self.assertRaisesRegex(AssertionError, "return pixels"):
            measure(frames, masks)

    def test_default_must_redraw_the_same_pan_without_protection(self):
        check = STUDY["check_policy_pair"]
        shot = dict(n=1, protectText=True, x=4, y=160, dark=False)
        plain = dict(shot, n=2, protectText=False)
        run = dict(ids=[1, 3], draws=[shot, plain, dict(shot, n=3)])
        check(run, 0, 2)
        for stamp in (1, 3):
            with self.assertRaises(AssertionError):
                check(run, 0, stamp)
        for change in (dict(x=5), dict(dark=True), dict(protectText=True)):
            run["draws"][1] = dict(plain, **change)
            with self.assertRaises(AssertionError):
                check(run, 0, 2)

    def test_native_motion_matches_both_policies_and_returns_exactly(self):
        measure = STUDY["region_motion"]
        masks = np.ones((1, 1, 1), bool)
        frames = np.zeros((8, 7, 1, 1, 1, 3), np.uint8)
        frames[::2, :, ...] = 240
        frames[:, 2::2] += 10
        frames[:, 5] += 1
        scores = measure(frames, masks)
        self.assertEqual([s["rgb"] for s in scores], [[0], [10], [1], [10]])
        frames[7, 5] -= 1
        with self.assertRaisesRegex(AssertionError, "return pixels"):
            measure(frames, masks)
        frames[7, 5] += 1
        frames[0, 6] -= 2
        with self.assertRaisesRegex(AssertionError, "Metal divergence"):
            measure(frames, masks)


class MaterialMotion(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name)
        for filename in ("capture.json", "samples.png", "masks.png"):
            (self.path / filename).write_bytes((ROOT / filename).read_bytes())

    def damage_record(self, change):
        path = self.path / "capture.json"
        record = json.loads(path.read_text())
        change(record["runs"][0])
        path.write_text(json.dumps(record))
        with self.assertRaises(AssertionError):
            STUDY["grade"](self.path)

    def test_require_physical_adapter(self):
        with self.assertRaises(AssertionError):
            STUDY["grade"](self.path, apple=True)
        path = self.path / "capture.json"
        record = json.loads((ROOT / "apple/capture.json").read_text())
        record["runs"][0]["renderer"]["isFallbackAdapter"] = True
        path.write_text(json.dumps(record))
        with self.assertRaises(AssertionError):
            STUDY["grade"](self.path, apple=True)

    def test_same_screenshot_twice(self):
        def repeat(run):
            run["ids"][1] = run["ids"][0]

        self.damage_record(repeat)

    def test_stale_preference(self):
        def stale(run):
            first_high = run["ids"][2 * STUDY["PER_SCENE"]]
            draw = next(d for d in run["draws"] if d["n"] == first_high)
            draw["high"] = False

        self.damage_record(stale)

    def damage_samples(self, change):
        path = self.path / "samples.png"
        with Image.open(path) as image:
            frames = np.array(image)
        change(frames.reshape(-1, 2, 5, frames.shape[1], 3))
        Image.fromarray(frames).save(path)
        with self.assertRaises(AssertionError):
            STUDY["grade"](self.path)

    def test_missing_ink(self):
        def erase(frames):
            frames[0, 0, 0, 0] = frames[0, 1, 0, 0]

        self.damage_samples(erase)

    def test_one_frozen_plate(self):
        def freeze(frames):
            frames[1 : STUDY["PER_SCENE"], :, 3] = frames[0, :, 3]

        self.damage_samples(freeze)


class LinuxMotion(unittest.TestCase):
    def test_ubuntu_preserves_medium_and_semibold(self):
        folder = ROOT / "linux"
        host = json.loads((folder / "capture.json").read_text())["host"]
        self.assertEqual(host["architecture"], "aarch64")
        self.assertTrue(host["os"].startswith("Ubuntu "))
        for name, expected in (("regular-masks.png", [159, 86]), ("masks.png", [460, 168])):
            with Image.open(folder / name) as image:
                positive, reverse = np.asarray(image).reshape(2, 80, 160, 3)
            core = (positive == 255).all(axis=2) & (reverse == 0).all(axis=2)
            self.assertEqual(core.reshape(2, -1).sum(axis=1).tolist(), expected)
        with (folder / "glyphs.csv").open(newline="") as stream:
            widths = {(r["scale"], r["weight"]): float(r["width"])
                      for r in csv.DictReader(stream) if r["script"] == "latin"}
        for scale in ("1", "1.25", "2"):
            self.assertGreater(widths[scale, "emphasized"], widths[scale, "regular"])

    def test_ubuntu_rejects_repeated_ids_and_unidentified_driver(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in ("masks.png", "samples.png"):
                (folder / name).write_bytes((ROOT / "linux" / name).read_bytes())
            for field in ("driver", "frame"):
                record = json.loads((ROOT / "linux/capture.json").read_text())
                if field == "driver":
                    record["host"]["driver"] = "other.json"
                else:
                    record["runs"][0]["ids"][1] = 1
                (folder / "capture.json").write_text(json.dumps(record))
                with self.subTest(field=field), self.assertRaises(AssertionError):
                    STUDY["grade"](folder, linux=True)


class WindowsMotion(unittest.TestCase):
    def setUp(self):
        # A synthetic two-line chart tests the grading contract independently
        # of the fonts and adapter installed in the Windows guest.
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name)
        mask = np.zeros((80, 160, 3), dtype=np.uint8)
        mask[10:20, 74:86] = mask[50:60, 74:86] = 255
        Image.fromarray(np.concatenate((mask, 255 - mask))).save(self.folder / "masks.png")
        draws = json.loads((ROOT / "linux/capture.json").read_text())["runs"][0]["draws"]
        self.host = dict(os="Windows 11 test", architecture="ARM64", dpi=96, renderScale=2,
                         adapter="Microsoft Basic Render Driver", driver="D3D11 / WARP", binary="a" * 64)
        self.run = dict(stem="windows", backend="D3D11", thicknesses=STUDY["THICKNESSES"],
                        draws=draws, count=len(draws), ids=[d["n"] for d in draws])
        self.samples = np.empty((len(draws), 2, 5, 400, 3), dtype=np.uint8)
        for i, draw in enumerate(draws):
            cells = self.samples[i]
            cells[:] = 220 if draw["high"] or draw["solid"] else 220 + i % 8
            cells[0, :, :120] = 16
            cells[0, :, 120:240] = 48
            if draw["dark"]:
                cells[:] = 255 - cells

    def grade(self):
        record = dict(host=self.host, runs=[self.run], sha256="b" * 64)
        (self.folder / "capture.json").write_text(json.dumps(record))
        Image.fromarray(self.samples.reshape(-1, 400, 3)).save(self.folder / "samples.png")
        return STUDY["grade"](self.folder, windows=True)

    def test_identified_windows_adapters(self):
        report = self.grade()
        self.assertEqual(report["live-primary"]["labels"], 400)
        self.host.update(adapter="Red Hat VirtIO GPU 3D controller",
                         driver="D3D11 / Red Hat VirtIO GPU 3D controller")
        self.assertEqual(self.grade(), report)

    def test_rejects_wrong_capture_metadata(self):
        for field, value in (("os", "Windows 10"), ("architecture", "AMD64"), ("dpi", 192),
                             ("renderScale", 1), ("binary", "unknown"), ("adapter", "unknown"),
                             ("driver", "D3D11 / Red Hat VirtIO GPU 3D controller")):
            original = self.host[field]
            self.host[field] = value
            with self.subTest(field=field), self.assertRaises(AssertionError):
                self.grade()
            self.host[field] = original

    def test_rejects_skipped_frame_and_single_faint_pixel(self):
        self.run["ids"][-1] += 1
        with self.assertRaises(AssertionError):
            self.grade()
        self.run["ids"][-1] -= 1
        self.samples[0, 0, 4, 120] = 160
        with self.assertRaisesRegex(AssertionError, "secondary"):
            self.grade()

    def test_both_roles_need_over_one_hundred_fully_covered_pixels(self):
        path = self.folder / "masks.png"
        with Image.open(path) as image:
            masks = np.array(image).reshape(2, 80, 160, 3)
        masks[0, 50:60, 74:76] = 254
        Image.fromarray(np.concatenate(masks)).save(path)
        with self.assertRaisesRegex(AssertionError, "fully covered pixels.*120, 100"):
            self.grade()

    def test_both_rows_must_show_the_same_binary_counter(self):
        shot = np.zeros((320, 128, 3), dtype=np.uint8)
        shot[4::160, 4:128:8] = 255
        self.assertEqual(STUDY["frame_id"](shot, shot[160:]), 65535)
        shot[4, 4] = 0
        with self.assertRaises(AssertionError):
            STUDY["frame_id"](shot, shot[160:])
        shot[164, 4] = 0
        self.assertEqual(STUDY["frame_id"](shot, shot[160:]), 65534)
        shot[4::160, 4] = 127
        with self.assertRaises(AssertionError):
            STUDY["frame_id"](shot, shot[160:])


class MetalMotion(unittest.TestCase):
    def test_stale_settings_queries_and_lenses(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for image in ("masks.png", "samples.png"):
                (folder / image).write_bytes((ROOT / "metal" / image).read_bytes())
            for field, value in (("high", False), ("reads", 1), ("lenses", 10)):
                record = json.loads((ROOT / "metal/capture.json").read_text())
                record["runs"][0]["draws"][2 * STUDY["PER_SCENE"]][field] = value
                (folder / "capture.json").write_text(json.dumps(record))
                with self.subTest(field=field), self.assertRaises(AssertionError):
                    STUDY["grade"](folder, metal=True)

    def test_paired_trials(self):
        path = ROOT / "metal/comparison.json"
        grade = STUDY["grade_reader"]
        for key, value in (("reads", 1), ("variant", "baseline"), ("ns", [1.] * 15),
                           ("ns", [1.] * 15 + [float("nan")])):
            report = json.loads(path.read_text())
            report["trials"][1][key] = value
            with self.subTest(key=key), self.assertRaises(AssertionError):
                grade(report, report["sha256"])
        with self.assertRaises(AssertionError):
            grade(json.loads(path.read_text()), "0" * 64)


if __name__ == "__main__":
    unittest.main()
