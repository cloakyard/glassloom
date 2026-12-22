"""Exercise the SwiftUI touch capture reader with known input and video clocks."""
from pathlib import Path
import runpy
import unittest


reader = runpy.run_path(str(Path(__file__).with_name("sample-touch.py")))
contacts = reader["contacts"]
align = reader["align_drag"]
geometry = reader["recording_geometry"]


def point(seconds, x, phase="move"):
    return dict(seconds=seconds, x=x, y=50, phase=phase)


class TouchMotionTests(unittest.TestCase):
    def test_midpoint_follows_a_fast_return_at_both_input_rates(self):
        # 24 pt out in 100 ms, back to the origin in 200 ms. The temporal
        # midpoint misses the turn. Changing the final hold must be immaterial.
        for hz, hold in [(60, .2), (120, .7)]:
            n = hz//10
            path = [point(0, 0, "down")]
            path += [point(.6+i/hz, 24*i/n) for i in range(1, n+1)]
            path += [point(.7+i/hz, 24-12*i/n) for i in range(1, 2*n+1)]
            trace = contacts(path+[point(.9+hold, 0, "up")])
            self.assertAlmostEqual(trace["travelPt"], 48)
            # The movie starts at an unrelated epoch. Its green marker arrives
            # 8 ms after the first delivered move.
            self.assertAlmostEqual(align(trace, 9, 9.608+1/hz, 9.9+hold), 9.708)

    def test_coalesced_moves_keep_their_order_and_do_not_invent_motion_during_a_hold(self):
        path = [point(0, 0, "down"), point(.6, 4), point(.6, 6), point(.7, 20)]
        trace = contacts(path+[point(1.4, 20, "up")])
        self.assertAlmostEqual(trace["halfTravel"], .6+.1*4/14)
        with self.assertRaises(ValueError):
            align(trace, 4, 4.8, 5.4)
        with self.assertRaises(ValueError):
            align(trace, 4, 4.6, 5.9)
        for end in [point(.8, 20, "cancel"), point(.5, 20, "up"), point(1, float("nan"), "up")]:
            with self.assertRaises(ValueError):
                contacts(path+[end])
        with self.assertRaises(ValueError):
            contacts([point(0, 3, "down"), point(.6, 3), point(1, 3, "up")])

    def test_phone_and_tablet_require_native_portrait_pixels(self):
        for width, height, scale in [(402, 874, 3), (834, 1194, 2), (1032, 1376, 2)]:
            marker = height/2+229
            data = dict(width=width, height=height, markerY=marker, scale=scale)
            w, h = width*scale, height*scale
            self.assertEqual(geometry(data, w, h), (scale, marker*scale))
            for size in [(h, w), (w//2, h//2), (w, h-1)]:
                with self.assertRaises(ValueError):
                    geometry(data, *size)


if __name__ == "__main__":
    unittest.main()
