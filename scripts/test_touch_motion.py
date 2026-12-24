"""Exercise the SwiftUI touch capture reader with known input and video clocks."""
from pathlib import Path
import runpy
import unittest

import numpy as np


reader = runpy.run_path(str(Path(__file__).with_name("sample-touch.py")))
contacts = reader["contacts"]
align = reader["align_drag"]
geometry = reader["recording_geometry"]


def point(seconds, x, phase="move"):
    return dict(seconds=seconds, x=x, y=50, phase=phase)


class TouchMotionTests(unittest.TestCase):
    def test_stationary_grip_survives_a_missing_drag_marker_without_borrowing_frames(self):
        # One red frame for the stationary grip. The next drag starts
        # with a green frame and cannot supply a release for this grip.
        pts = np.array([0, .2, 1.45, 1.6, 1.9, 2.1])
        runs = [(-1, 0), (0, 1), (2, 2), (1, 4), (2, 5)]
        grip = [point(0, 0, "down"), point(.7, 0, "up")]
        select = reader["slider_hold"]
        self.assertEqual(list(select(pts, runs, grip)), [0, 1, 3])
        with self.assertRaises(ValueError):
            select(pts, runs, [grip[0], point(.7, 30, "up")])
        with self.assertRaises(ValueError):
            select(pts, runs[:1]+runs[2:], grip)

    def test_slider_chart_rejects_both_an_opaque_cap_and_a_missing_cap(self):
        check = reader["check_slider_hold"]
        for scale in (2, 3):
            bare = np.full((206*scale, 312*scale, 3), 210, dtype=np.uint8)
            bare[:, 156*scale:166*scale] = [158, 191, 222]
            bare[40*scale:46*scale, 30*scale:156*scale] = [0, 134, 254]
            rest = bare.copy()
            rest[31*scale:55*scale, 138*scale:174*scale] = 255
            raised = bare.copy()
            raised[24*scale:26*scale, 146*scale:166*scale] = [40, 100, 150]
            check(rest, raised, rest, scale)
            with self.assertRaisesRegex(ValueError, "rim"):
                check(rest, bare, rest, scale)
            with self.assertRaisesRegex(ValueError, "rail"):
                check(rest, rest, rest, scale)
            raised[31*scale:39*scale] = 180
            with self.assertRaisesRegex(ValueError, "stripes"):
                check(rest, raised, rest, scale)

    def test_slider_drags_skip_short_taps_and_isolate_clock_failures(self):
        # No red frame for the rail tap. The stepped drags must still be
        # paired with contacts 6 and 7, even after a corrupt earlier drag.
        def stroke(end):
            return [point(0, 0, "down"), point(.5, 2*end), point(1, 20*end), point(1.5, 20*end, "up")]

        hold = [point(0, 0, "down"), point(.8, 0, "up")]
        paths = [hold, stroke(1), stroke(-1), hold, hold, stroke(1), stroke(-1)]
        pts = np.arange(800)/100
        runs = [(phase, start+offset) for start in (0, 200, 400, 600)
                for phase, offset in enumerate((0, 50, 150))]
        runs[6:6] = [(0, 360), (2, 395)]
        pts[80] = .45
        pts[750:] += .25
        entries, selected = reader["slider_drags"](pts, runs, paths)
        self.assertIn("excluded", entries["beyond"])
        self.assertIn("excluded", entries["steps-return"])
        self.assertNotIn("released", entries["return"]["frames"])
        self.assertEqual(entries["steps"]["file"], "gesture-6.json")
        self.assertIn(("steps", "up", 0), selected[550])
        self.assertTrue(all(200 <= i < 360 or 400 <= i < 600 for i in selected))
        with self.assertRaises(ValueError):
            reader["slider_drags"](pts, runs, paths[1:])
        with self.assertRaises(ValueError):
            reader["slider_drags"](pts, runs[:-1], paths)
        paths[5] = stroke(-1)
        with self.assertRaisesRegex(ValueError, "gesture-6"):
            reader["slider_drags"](pts, runs, paths)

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
