"""Negative controls for automatic shape inheritance and ordered geometry changes."""

import json
import runpy
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

VERIFY = runpy.run_path(str(Path(__file__).with_name("verify-inherited-corners.py")))


class InheritedCorners(unittest.TestCase):
    def setUp(self):
        self.native = VERIFY["reference"](1)
        self.sample = self.native.copy()

    def grade(self):
        return VERIFY["contours"](self.sample, self.native, 1, live=False, dark=False)

    def test_native_samples_and_four_coverage_levels(self):
        for scale in (1, 2):
            native = VERIFY["reference"](scale)
            quantized = np.rint(
                np.rint(native.astype(float) * 4 / 255) * 255 / 4
            ).astype(np.uint8)
            result = VERIFY["contours"](
                quantized, native, scale, live=False, dark=False
            )
            self.assertEqual(result["masks"], 36)
            self.assertEqual(result["changes"], 27)

    def test_solid_stand_in_for_a_lens(self):
        with self.assertRaisesRegex(AssertionError, "center level"):
            VERIFY["contours"](self.sample, self.native, 1, live=True, dark=False)

    def test_live_calibration_for_each_appearance(self):
        for dark, level in ((False, 244), (True, 105)):
            lens = np.rint(self.native / 255 * level).astype(np.uint8)
            result = VERIFY["contours"](lens, self.native, 1, live=True, dark=dark)
            self.assertEqual(result["changes"], 27)
            with self.assertRaisesRegex(AssertionError, "center level"):
                VERIFY["contours"](lens, self.native, 1, live=True, dark=not dark)

    def test_parent_only_change_stalls(self):
        self.sample[3, 0] = self.sample[2, 0]
        with self.assertRaises(AssertionError):
            self.grade()

    def test_nested_scope_ignored(self):
        self.sample[1:9, 1] = self.sample[0, 1]
        with self.assertRaises(AssertionError):
            self.grade()

    def test_scope_survives_removal(self):
        self.sample[9:, 1] = self.sample[8, 1]
        with self.assertRaisesRegex(AssertionError, "restoration"):
            self.grade()

    def test_minimum_lost(self):
        tile = self.sample[4, 1]
        tile[12:148, 12:148] = 255
        with self.assertRaises(AssertionError):
            self.grade()

    def test_reversed_leading_corners_with_correct_child_frame(self):
        cell = self.sample[0, 2]
        cell[:, 6:138] = cell[:, 6:138][:, ::-1].copy()
        self.sample[9:, 2] = cell
        with self.assertRaises(AssertionError):
            self.grade()

    def test_single_backing_pixel_translation(self):
        for scale in (1, 2):
            native = VERIFY["reference"](scale)
            sample = native.copy()
            sample[3, 2] = np.roll(sample[3, 2], 1, axis=0)
            with self.assertRaises(AssertionError):
                VERIFY["contours"](sample, native, scale, live=False, dark=False)

    def test_one_backing_pixel_difference_after_reversal(self):
        self.sample[8, 0, 100, 100] -= 1
        with self.assertRaisesRegex(AssertionError, "reversal return"):
            self.grade()

    def test_missing_smallest_step(self):
        self.sample[5, 1] = self.sample[4, 1]
        native = self.native / 255
        with self.assertRaisesRegex(AssertionError, "signed area change"):
            VERIFY["verify_steps"](
                self.sample / 255, native, np.ones_like(native, dtype=bool)
            )

    def test_changed_region_wrong_but_area_still_correct(self):
        self.sample[5, 1] = np.roll(self.sample[5, 1], 1, axis=0)
        native = self.native / 255
        with self.assertRaisesRegex(AssertionError, "changed region"):
            VERIFY["verify_steps"](
                self.sample / 255, native, np.ones_like(native, dtype=bool)
            )

    def test_mac_reversal_with_tessellated_and_analytic_edges(self):
        self.check_reversal("mac", "outer", 1172 / 1312)

    def test_windows_reversal_with_tessellated_and_analytic_edges(self):
        self.check_reversal("windows", "rtl", 384 / 432)

    def check_reversal(self, host, case, original):
        # Replay the original two captures in the otherwise identical run.
        # Only the affected solid corner at 4 → 5 should fail the change check.
        archive = VERIFY["STUDY"]
        current = archive / host
        column = VERIFY["COLUMNS"].index(case)
        with tempfile.TemporaryDirectory() as directory:
            replay = Path(directory)
            shutil.copyfile(current / "host.json", replay / "host.json")
            shutil.copyfile(current / "restore.png", replay / "restore.png")
            for index in range(len(VERIFY["DELTAS"])):
                source = archive / "before" / host if index in (4, 5) else current
                frame = f"frame{index}.png"
                shutil.copyfile(source / frame, replay / frame)
            with self.assertRaisesRegex(AssertionError, "changed region") as failure:
                VERIFY["grade"](replay, host)
            _, changes = failure.exception.args[0]
            self.assertEqual(np.argwhere(changes < 0.9).tolist(), [[4, column]])
            self.assertAlmostEqual(changes[4, column], original)
        after = VERIFY["grade"](current, host)["solid"]
        self.assertGreaterEqual(after["minimumDecisiveChangeOverlap"][case], 0.9)

    def test_dim_interior_above_the_binary_cutoff(self):
        self.sample[3, 0, 45:75, 45:75] = 200
        with self.assertRaisesRegex(AssertionError, "fractional coverage"):
            self.grade()

    def test_truncated_window(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "host.json").write_text(json.dumps({"os": "Ubuntu", "scale": 1}))
            Image.new("RGB", (480, 383)).save(root / "frame0.png")
            with self.assertRaisesRegex(AssertionError, "frame0"):
                VERIFY["grade"](root, "linux")

    def test_full_board_restoration_excludes_only_button_row(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "host.json").write_text(json.dumps({"os": "Ubuntu", "scale": 1}))
            board = np.zeros((384, 480, 3), dtype=np.uint8)
            for index, sample in enumerate(self.native):
                row = np.concatenate(sample, axis=1)[:, :, None]
                board[:160] = row
                board[160:320] = np.rint(row / 255 * 244)
                Image.fromarray(board).save(root / f"frame{index}.png")
            restore = root / "restore.png"
            board[320:, :, 0] = 128
            Image.fromarray(board).save(restore)
            self.assertTrue(VERIFY["grade"](root, "linux")["restored"])
            board[319, 0] = 1
            Image.fromarray(board).save(restore)
            with self.assertRaisesRegex(AssertionError, "return frame"):
                VERIFY["grade"](root, "linux")
            board[319, 0, 0] = 0
            Image.fromarray(board).save(restore)
            with self.assertRaisesRegex(AssertionError, "color leak"):
                VERIFY["grade"](root, "linux")
