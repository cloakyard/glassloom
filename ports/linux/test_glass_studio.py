"""Check the offline Glass Studio graders without a running display."""
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageOps

if __package__:
    from . import glass_studio as studio
else:
    import glass_studio as studio


class GripFrames(unittest.TestCase):
    def captures(self, replace=None, mutate=lambda *_: None):
        def frame(_, name, size):
            width, height = size
            self.assertEqual(size, (830, 590) if name.startswith("compact-") else (980, 640))
            source = replace.get(name, name) if replace else name
            x, y, held = studio.GRIP_STOPS[source]
            image = np.full((height, width, 3), 80 if width == 830 else 160, dtype=np.int16)
            radius = 60 if held else 52
            yy, xx = np.ogrid[:height, :width]
            mask = np.maximum(0, np.abs(xx - x) - 69) ** 2 + (yy - y) ** 2 <= radius ** 2
            image[mask] = 240
            if name in ("Tab", "after-Tab"):
                image[28:34, 30:162] = 255
            mutate(name, image)
            return image

        with patch.object(studio, "frame", frame):
            return studio.verify_grip(None)

    def test_held_and_resting_resize(self):
        bounds = self.captures()
        self.assertEqual(bounds["hold"], bounds["compact-hold"])
        self.assertNotEqual(bounds["released"], bounds["compact-released"])
        self.assertEqual(bounds["released"], bounds["final"])

    def test_missed_drag_or_stale_release(self):
        for name, source in [
            ("compact-hold", "compact-anchor"),
            ("compact-nudge", "compact-hold"),
            ("expand", "compact-clamp"),
            ("Escape", "before-Escape"),
            ("after-Escape", "anchor"),
            ("Tab", "before-Tab"),
            ("after-Tab", "released"),
        ]:
            error = "2 pt nudge" if name == "compact-nudge" else name
            with self.subTest(name=name), self.assertRaisesRegex(AssertionError, error):
                self.captures({name: source})

    def test_small_drift_despite_position_tolerance(self):
        for target in ("compact-hold", "after-Tab", "after-Escape"):
            def shift(name, image):
                if name == target:
                    image[110:] = np.roll(image[110:], 1, axis=1)

            with self.subTest(target=target), self.assertRaisesRegex(AssertionError, "drifted"):
                self.captures(mutate=shift)

    def test_menu_focus_and_return_pixels(self):
        def change(name, image):
            if name == "Tab":
                image[28:34, 30:162] = 160

        with self.assertRaisesRegex(AssertionError, "keyboard focus"):
            self.captures(mutate=change)

        def stale(name, image):
            if name == "final":
                image[360, 590] ^= 1

        with self.assertRaisesRegex(AssertionError, "restore"):
            self.captures(mutate=stale)


class RiverFrames(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with Image.open(studio.ROOT / "crates/glassloom/examples/fieldwork/river.jpg") as image:
            cls.backdrop = np.array(ImageOps.fit(image, (980, 640), method=Image.Resampling.BILINEAR),
                                    dtype=np.int16)
        cls.backdrop[:, 628:] = 190
        cls.backdrop[156:180, 744:834] = (0, 122, 255)
        cls.backdrop[357:390, 875:935] = (0, 122, 255)
        cls.backdrop[259:265, 666:673] = 255
        cls.backdrop[583:589, 124:130] = 255

    @staticmethod
    def circle(x, y, radius):
        yy, xx = np.ogrid[:640, :980]
        return (xx + .5 - x) ** 2 + (yy + .5 - y) ** 2 <= radius ** 2

    def captures(self, mutate=lambda *_: None):
        def frame(_, name):
            x, y, held = studio.RIVER_STOPS["start" if name in ("off", "on") else name]
            image = self.backdrop.copy()
            image[self.circle(x, y, 108 if held else 100)] ^= 32 if name == "off" else 128
            if name == "off":
                image[357:390, 875:935] = 180
            mutate(name, image)
            return image

        with patch.object(studio, "frame", frame):
            return studio.verify_river(None)

    def test_round_trip(self):
        bounds, error, changed = self.captures()
        self.assertEqual(error, 0.)
        self.assertEqual(changed, 1.)
        self.assertEqual(bounds["start"], [148, 113, 200, 200])
        self.assertEqual(bounds["regrip"], [263, 127, 216, 216])
        self.assertEqual(bounds["start"], bounds["released"])

    def test_misalignment_or_missing_expansion(self):
        for x, radius in [(251, 108), (248, 100)]:
            with self.subTest(x=x, radius=radius), self.assertRaises(AssertionError):
                studio.river_circle("hold", self.circle(x, 213, radius))

    def test_same_box_wrong_contour(self):
        square = np.zeros((640, 980), dtype=bool)
        square[113:313, 148:348] = True
        with self.assertRaisesRegex(AssertionError, "outside"):
            studio.river_circle("start", square)
        missing = self.circle(248, 213, 100)
        missing[220:, 252:] = False
        with self.assertRaisesRegex(AssertionError, "rim"):
            studio.river_circle("start", missing)
        hollow = self.circle(248, 213, 100) & ~self.circle(248, 213, 90)
        with self.assertRaisesRegex(AssertionError, "interior"):
            studio.river_circle("start", hollow)

    def test_refraction_checks_the_lens(self):
        switch_only = self.backdrop.copy()
        switch_only[357:390, 875:935] = 180
        with self.assertRaisesRegex(AssertionError, "refraction changed only"):
            studio.river_refraction(self.backdrop, switch_only, self.backdrop)
        with self.assertRaisesRegex(AssertionError, "expected Refraction off"):
            studio.river_refraction(self.backdrop, self.backdrop, self.backdrop)
        switch_only[50, 300] ^= 64
        with self.assertRaisesRegex(AssertionError, "changed the backdrop"):
            studio.river_refraction(self.backdrop, switch_only, self.backdrop)

    def test_wrong_photo(self):
        def change(_, image):
            image[100:230, 30:580] ^= 128

        with self.assertRaisesRegex(AssertionError, "photo"):
            self.captures(change)

    def test_wrong_controls(self):
        for x, y in [(790, 168), (905, 371), (670, 262), (127, 586)]:
            image = self.backdrop.copy()
            image[y-18:y+18, x-42:x+42] = 138
            with self.subTest(x=x, y=y), self.assertRaises(AssertionError):
                studio.river_controls(image)

    def test_transient_control_change(self):
        def change(name, image):
            if name == "channel":
                image[371, 905] = 0

        with self.assertRaisesRegex(AssertionError, "inspector"):
            self.captures(change)

    def test_stale_pixels_after_return(self):
        def change(name, image):
            if name == "released":
                image[213, 248] ^= 32

        with self.assertRaisesRegex(AssertionError, "return frame"):
            self.captures(change)


if __name__ == "__main__":
    unittest.main()
