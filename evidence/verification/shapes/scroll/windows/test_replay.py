"""Counterexamples for the touch and image checks in the Windows archive."""
from copy import deepcopy
import json
import unittest

import numpy as np

from verify import HERE, grade, measure, pixels, COLORS


class Recheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trace = json.loads((HERE / "light.json").read_text())
        cls.offsets, cls.faces = pixels(HERE, "light", cls.trace["hashes"])

    def test_wrong_exposed_band(self):
        image = np.broadcast_to(COLORS[np.arange(352) // 96, None], (352, 520, 3)).copy()
        measure(image)
        image[96, 8] = COLORS[0]
        with self.assertRaises(AssertionError):
            measure(image)

    def test_each_lens_must_change(self):
        for n in range(3):
            with self.subTest(lens=n), self.assertRaises(AssertionError):
                frozen = self.faces.copy()
                frozen[:, n] = frozen[0, n]
                grade(self.trace, self.offsets, frozen, "light")

    def test_missing_glass(self):
        frames = self.faces.copy()
        frames[:, 2] = COLORS[(self.offsets[:, None] + np.arange(146, 198)) // 96][:, :, None]
        with self.assertRaises(AssertionError):
            grade(self.trace, self.offsets, frames, "light")

    def test_wrong_theme(self):
        with self.assertRaises(AssertionError):
            grade(self.trace, self.offsets, self.faces, "dark")

    def test_wrong_order_or_unexpected_motion(self):
        for phase in ("forward-rest", "reverse-rest", "catch-held", "catch-rest", "cancel-rest"):
            history = deepcopy(self.trace)
            reads = [row for row in history["reads"] if row[0] == phase]
            reads[-2][-1] = 0
            with self.subTest(phase=phase), self.assertRaises(AssertionError):
                grade(history, self.offsets, self.faces, "light")

    def test_lift_is_not_cancellation(self):
        history = deepcopy(self.trace)
        history["events"][-1][1] = "up"
        with self.assertRaises(AssertionError):
            grade(history, self.offsets, self.faces, "light")


if __name__ == "__main__":
    unittest.main()
