"""A press must reverse with appearance, release outside and recover on re-entry."""
import runpy
import unittest
from pathlib import Path

import numpy as np

verify = runpy.run_path(str(Path(__file__).with_name("verify-prominent.py")))


class PressTests(unittest.TestCase):
    def setUp(self):
        rest, held = np.array([0, 106, 232]), np.array([0, 86, 212])
        self.colors = {"rest": rest, "held": held, "drag-out": rest, "reentered": held,
                       "released": rest, "cancelled": rest}

    def test_appearance(self):
        self.assertEqual(verify["press"](self.colors, "light"), [0, -20, -20])
        with self.assertRaises(AssertionError):
            verify["press"](self.colors, "dark")

    def test_stale_drag_frame(self):
        for phase in ("drag-out", "reentered", "released", "cancelled"):
            with self.subTest(phase=phase), self.assertRaises(AssertionError):
                stale = self.colors["rest" if phase == "reentered" else "held"]
                verify["press"]({**self.colors, phase: stale}, "light")

    def test_missing_feedback(self):
        with self.assertRaises(AssertionError):
            verify["press"]({name: self.colors["rest"] for name in self.colors}, "light")
