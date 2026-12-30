"""Calibration and negative controls for SwiftUI Material phase measurements."""

from pathlib import Path
import runpy
import tempfile
import unittest

import numpy as np

STUDY = runpy.run_path(str(Path(__file__).resolve().parents[1] / "evidence/verification/material-phases/verify.py"))


def sweep(scale, width):
    x = np.arange(128 * scale) // scale
    frames = []
    for phase in range(2 * width + 1):
        bars = np.where(((x + phase) // width) % 2, 255, 16).astype(np.uint8)
        image = np.broadcast_to(bars[None, :, None], (480 * scale, 128 * scale, 3))
        frames.append(STUDY["compress"](image, scale))
    return np.stack(frames)


class MaterialPhases(unittest.TestCase):
    def test_exact_cells_and_registration_at_both_scales(self):
        for width in (3, 8, 26):
            one, two = [STUDY["samples"](sweep(s, width), s, width) for s in (1, 2)]
            np.testing.assert_array_equal(one, two)
            for phase, frame in enumerate(one):
                expected = np.where(((np.arange(24, 88) + phase) // width) % 2, 255, 16)
                np.testing.assert_array_equal(frame[0, :, 0], expected)

    def test_no_loss_at_one_physical_pixel(self):
        data = sweep(2, 8)
        image = np.zeros((960, 256, 3), dtype=np.uint8)
        image[0] = data[1, :256]
        image[2 * (144 - 8), 49, 2] = 1
        data[1] = STUDY["compress"](image, 2)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "samples.png"
            STUDY["sheet"](path, data, 2, 17)
            recovered = STUDY["sheet"](path, None, 2, 17)
        np.testing.assert_array_equal(data, recovered)
        frame = STUDY["samples"](recovered, 2, 8)[1]
        self.assertEqual(frame[1, 0, 2], 1 / 64)
        self.assertEqual(frame.sum(), 1 / 64)

    def test_rejects_missing_reordered_or_stale_phases_and_false_return(self):
        data = sweep(2, 3)
        stale = data.copy()
        stale[1] = stale[0]
        misaligned = data.copy()
        misaligned[2, 255, 2] ^= 255
        dirty = data.copy()
        dirty[-1, -1, 1] -= 1
        for bad in (data[:-1], data[::-1], stale, misaligned, dirty):
            with self.assertRaises(AssertionError):
                STUDY["samples"](bad, 2, 3)

    def test_step_error_catches_opposite_motion_despite_equal_magnitude(self):
        seq = STUDY["samples"](sweep(2, 8), 2, 8)
        inverted = 271 - seq
        np.testing.assert_array_equal(abs(np.diff(seq, axis=0)), abs(np.diff(inverted, axis=0)))
        errors = STUDY["errors"](inverted, seq)
        self.assertEqual(errors["step"].shape, (16, 5))
        np.testing.assert_array_equal(errors["step"], np.full((16, 5), 2 * 239 / 8))
        np.testing.assert_array_equal(STUDY["local"](seq)[0, 0], [-239, 239] * 3)

    def test_static_offset_and_linear_gradient_cancel(self):
        seq = STUDY["samples"](sweep(2, 8), 2, 8)
        changed = seq + np.arange(64)[None, None, :, None] + 5
        errors = STUDY["errors"](changed, seq)
        self.assertEqual(errors["rgb"].mean(), 36.5)
        for name in ("step", "excursion"):
            self.assertFalse(errors[name].any())
        np.testing.assert_array_equal(STUDY["local"](seq), STUDY["local"](changed))

    def test_hardware_conditions_cannot_be_substituted(self):
        for obj, field, value in (("swiftui", "keyWindow", False), ("swiftui", "scale", 1),
                                  ("web", "adapter", "software"), ("web", "shader", "")):
            info = STUDY["load"](STUDY["HERE"] / "capture.json")
            row = info[obj]["light"] if obj == "swiftui" else info[obj]["observations"][0]
            row[field] = value
            with self.assertRaises(AssertionError):
                STUDY["validate"](info)


if __name__ == "__main__":
    unittest.main()
