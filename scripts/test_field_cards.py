"""Keep the macOS focus check independent of the title bar and the stroke color."""
from pathlib import Path
import runpy
import unittest

import numpy as np

grade = runpy.run_path(str(Path(__file__).with_name("verify-field-cards.py")))


class FieldCardFocus(unittest.TestCase):
    card = np.array([249, 232, 218])
    background = np.array([242, 211, 180])

    def fixture(self, scale, offset):
        idle = np.full((112 * scale, 400 * scale, 3), self.background)
        y, x = 24 * scale + offset, 48 * scale
        bottom, right = y + 64 * scale, x + 304 * scale
        idle[y:bottom, x:right] = self.card
        focused = idle.copy()
        focused[y:bottom, x:right] = [0, 76, 157]
        w = 2 * scale
        focused[y+w:bottom-w, x+w:right-w] = self.card
        return idle, focused

    def ratio(self, idle, focused, scale):
        edges = grade["card_edges"](idle, self.card, scale)
        return grade["focus_contrast"](focused, edges, self.card, self.background)

    def test_whole_and_fractional_point_origins(self):
        for scale in (1, 2):
            for offset in range(scale + 1):
                with self.subTest(scale=scale, offset=offset):
                    idle, focused = self.fixture(scale, offset)
                    self.assertAlmostEqual(self.ratio(idle, focused, scale), 5.85, places=2)

    def test_thin_or_broken_ring_on_any_edge(self):
        idle, focused = self.fixture(2, 2)
        for point in ((53, 400), (174, 400), (112, 99), (112, 700)):
            with self.subTest(point=point):
                broken = focused.copy()
                broken[point] = self.card
                self.assertLess(self.ratio(idle, broken, 2), 3)
        focused[51:54] = idle[51:54]
        self.assertLess(self.ratio(idle, focused, 2), 3)

    def test_cannot_search_for_a_displaced_stroke(self):
        idle, focused = self.fixture(2, 2)
        self.assertLess(self.ratio(idle, np.roll(focused, 1, axis=0), 2), 3)
        with self.assertRaisesRegex(AssertionError, "unexpected card bounds"):
            self.ratio(np.roll(idle, 1, axis=0), focused, 2)

    def test_contrast_against_the_outer_background(self):
        idle, focused = self.fixture(1, 0)
        gray = np.full(3, 130)
        self.assertGreater(grade["contrast"](gray, self.card), 3)
        focused[24:26] = gray
        self.assertLess(self.ratio(idle, focused, 1), 3)
