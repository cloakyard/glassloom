"""Exercise the SwiftUI touch capture reader with known input and video clocks."""
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy as np


reader = runpy.run_path(str(Path(__file__).with_name("sample-touch.py")))
contacts = reader["contacts"]
align = reader["align_drag"]
geometry = reader["recording_geometry"]


def point(seconds, x, phase="move"):
    return dict(seconds=seconds, x=x, y=50, phase=phase)


class TouchMotionTests(unittest.TestCase):
    def test_six_drags_use_only_the_marker_segment_for_stills_clips_and_timing(self):
        # SpringBoard and the fixture both have a frame at 1.4 s. Only
        # the one after the clock reset belongs to the first held button.
        lead = [0, 1.4, 3.0]
        pts = lead + list(np.arange(181) / 10)
        rgb = np.zeros((len(pts), 3), dtype=np.uint8)
        for i in range(6):
            down = len(lead) + 10 + 30*i
            rgb[down:down+5, 0] = 255
            rgb[down+5:down+10, 1] = 255
            rgb[down+10:down+16, 2] = 255
        probes = [
            json.dumps({"streams": [dict(width=804, height=1748)]}),
            json.dumps({"frames": [dict(best_effort_timestamp_time=t) for t in pts]}),
            rgb.tobytes(),
        ]
        sample, export = reader["sample"], Mock()
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / "conditions.json").write_text(json.dumps(
                dict(width=402, height=874, scale=2, markerY=666)))
            drag = [point(0, 0, "down"), point(.5, 1), point(.9, 10), point(1, 10, "up")]
            for i in range(6):
                (folder / f"gesture-{i+1}.json").write_text(json.dumps(drag))
            with patch.dict(sample.__globals__, export_frames=export), \
                    patch("subprocess.check_output", side_effect=probes), patch("subprocess.run") as run:
                sample(Path("input.mp4"), folder)
            frames = export.call_args.args[2]
            self.assertIn(("button", "held", -80), frames[len(lead) + 14])
            self.assertGreaterEqual(min(frames), len(lead))
            timeline = json.loads((folder / "timeline.json").read_text())["movieSeconds"]
            self.assertEqual(timeline["button"]["presentationSeconds"].count(1.4), 1)
            for call, start, stop in [(run.call_args_list[0], 128, 176), (run.call_args_list[1], 8, 116)]:
                cmd = call.args[0]
                self.assertNotIn("-ss", cmd)
                self.assertIn(f"trim=start_frame={len(lead)+start}:end_frame={len(lead)+stop},",
                              cmd[cmd.index("-vf")+1])

    def test_clock_reset_within_or_between_drags_or_in_either_margin_fails(self):
        markers = [(i, i+5, i+10) for i in range(10, 180, 30)]
        for reset in (9, 14, 26, 173):
            pts = np.arange(181) / 10
            pts[reset:] -= 1
            with self.subTest(reset=reset), self.assertRaisesRegex(ValueError, "continuous"):
                reader["control_clock"](pts, markers)
        with self.assertRaisesRegex(ValueError, "six"):
            reader["control_clock"](np.arange(181) / 10, markers[:-1])

    def test_tab_stamp_distinguishes_press_from_lift_without_guessing_missing_marks(self):
        stamp = runpy.run_path(str(Path(__file__).with_name("compare-tabs")))["marker"]
        for scale in (2, 3):
            rows = np.zeros((2, 320*scale, 3), dtype=np.uint8)
            rows[0, 200*scale:206*scale] = [10, 234, 249]  # Gesture 29
            rows[1, 16*scale:24*scale] = [237, 13, 20]
            self.assertIsNone(stamp(rows, scale))  # Before the first reading
            rows[1, 122*scale:128*scale] = [235, 5, 240]
            self.assertEqual(stamp(rows, scale), (28, "press", 15))
            rows[1, 16*scale:24*scale] = [0, 255, 0]
            self.assertIsNone(stamp(rows, scale))  # A drag has no clock index
            rows[1, 16*scale:24*scale] = [0, 20, 238]
            self.assertEqual(stamp(rows, scale), (28, "release", 15))
            rows[1, 128*scale:134*scale] = [255, 0, 255]
            self.assertIsNone(stamp(rows, scale))  # Two visible stamps

    def test_release_probes_keep_visible_samples_without_interpolating_dropped_frames(self):
        read = reader["release_frames"]
        motion = [{"elapsed": t, "bindings": {"slider": value}}
                  for t, value in [(.018, .6), (.039, .61), (.151, .602), (.336, .6)]]
        for scale in (2, 3):
            # Two different rails meet behind the cap. The blue fill
            # alone must never be classified as the white resting thumb.
            rails = np.full((8, 320*scale, 3), 185., dtype=float)
            rails[:, :180*scale] = [0, 130, 255]
            rails[4, 162*scale:198*scale] = 255
            rails[5:, 162*scale:199*scale] = 255
            result = read([3, -1, 0, 0, 2, 2, 3, 0], rails, scale, motion, 1, 7)
            self.assertEqual(result["missing"], 1)
            frames = result["observed"]
            self.assertEqual([r["frame"] for r in frames], [2, 4, 6])
            self.assertIsNone(frames[0]["cap"])
            self.assertEqual((frames[1]["elapsed"], frames[1]["slider"]), (.151, .602))
            self.assertEqual(frames[1]["cap"], {"centerPt": 180, "widthPt": 36})
            self.assertEqual(frames[2]["cap"], {"centerPt": 180.5, "widthPt": 37})
            # Just the brighter side clears the threshold partway through
            # the fade. Its interior must never count as a cap boundary.
            rails[4, 158*scale:162*scale] = 235
            self.assertIsNone(reader["solid_cap"](rails[4], scale))
            for invalid in ([1, 0], [4, 4]):
                self.assertIn("excluded", read(invalid, rails, scale, motion, 0, 2))

    def test_slider_binding_checks_the_return_path_and_skips_unobserved_samples(self):
        measure = reader["slider_binding"]
        path = [point(0, 200, "down"), point(.02, 189), point(.04, 180), point(.08, 120, "up")]
        self.assertIsNone(measure(path))
        for i, value in [(0, .75), (2, .75-10/252), (3, .75-70/252)]:
            path[i]["bindings"] = {"slider": value}
        result = measure(path)
        self.assertEqual((result["events"], result["firstChangePt"], result["maxErrorPt"]), (3, -20, 0))
        self.assertEqual((result["contactCrossingPt"], result["dispatchCrossingPt"],
                          result["unappliedTravelPt"]), (-11, -20, -10))
        path[2]["bindings"]["slider"] = .75
        self.assertEqual(measure(path)["maxErrorPt"], 10)
        del path[3]["bindings"]
        with self.assertRaisesRegex(ValueError, "final slider binding"):
            measure(path)

    def test_slider_recognition_is_measured_before_release(self):
        measure = reader["slider_binding"]
        # The 16.5 pt contact belongs to the next delivered packet.
        path = [point(i/100, x) for i, x in enumerate([0, 10, 14, 15, 16.5, 18, 20, 66])]
        path[0]["phase"], path[-1]["phase"] = "down", "up"
        for p, travel in zip(path, [0, 0, 0, 0, None, 1, 4, 52]):
            if travel is not None:
                p["bindings"] = {"slider": .25+travel/252}
        result = measure(path)
        self.assertEqual(result["endErrorPt"], 4)
        self.assertEqual(result["previousDispatch"], {
            "originPt": 14, "moves": 2, "maxErrorPt": 0, "endErrorPt": 0})
        path[-1]["bindings"]["slider"] += 3/252
        self.assertEqual(measure(path)["previousDispatch"]["endErrorPt"], 3)
        self.assertIsNone(measure([path[0], path[-1]])["previousDispatch"])

    def test_control_drags_keep_their_own_rows_and_clocks_after_a_late_picker(self):
        for repeat in (False, True):
            with self.subTest(repeat=repeat):
                self.check_control_drags(repeat)

    def check_control_drags(self, repeat):
        names = ["02-press", "03-leave", "04-picker-forward", "05-picker-return"]
        if repeat:
            names.extend(["06-picker-repeat-forward", "07-picker-repeat-return",
                          "09-slider-forward", "10-slider-return", "11-slider-repeat-forward",
                          "12-slider-repeat-return", "13-switch-on", "14-switch-off", "15-switch-short"])
        else:
            names.extend(["07-slider-forward", "08-slider-return", "09-switch-on", "10-switch-off",
                          "11-switch-short"])
        pts = np.arange(len(names)*200)/100
        runs = [(phase, start+offset) for start in range(0, len(pts), 200)
                for phase, offset in enumerate((0, 50, 150))]
        # One delayed picker frame and a stationary hold between controls.
        runs[7] = (1, 480)
        slot = 6 if repeat else 4
        runs[slot*3:slot*3] = [(0, slot*200-40), (2, slot*200-10)]
        read = reader["control_drags"]
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in names:
                dx = -10 if name.endswith(("-off", "-return")) else 10
                trace = [point(0, 0, "down"), point(.5, dx), point(1.5, dx, "up")]
                (folder/(name+".json")).write_text(json.dumps(trace))
            entries, selected = read(pts, runs, folder)
            self.assertIn("excluded", entries["picker-forward"])
            self.assertFalse(entries["picker-forward"]["frames"])
            self.assertIn(("press", "up", -80), selected[150])
            self.assertIn(("picker-return", "up", 0), selected[750])
            if repeat:
                self.assertIn(("picker-repeat-forward", "up", 0), selected[950])
                self.assertIn(("slider-repeat-return", "up", 80), selected[1950])
            self.assertIn(("slider-forward", "up", 80), selected[slot*200+150])
            self.assertIn(("switch-short", "up", 195), selected[len(pts)-50])
            # The iPad movie showed blue, green, blue on the first
            # picker drag. Keep its slot empty and the next drag aligned.
            partial, frames = read(pts, runs[:6]+runs[7:], folder)
            self.assertIn("Missing down", partial["picker-forward"]["excluded"])
            self.assertFalse(partial["picker-forward"]["frames"])
            self.assertEqual(partial["picker-return"], entries["picker-return"])
            self.assertEqual(frames, selected)
            with self.assertRaisesRegex(ValueError, "complete drags"):
                read(pts, runs[:6]+runs[9:], folder)
            with self.assertRaisesRegex(ValueError, "complete drags"):
                read(pts, runs[1:], folder)
            # Even stamped release probes cannot borrow a frame beyond
            # a clock reset. Keep the first reading and count the gap.
            up = slot*200+150
            pts[up+5] = 0
            indices = np.full(len(pts), -1)
            indices[up+2], indices[up+8] = 0, 1
            trace = [point(0, 0, "down"), point(.5, 10), point(1.5, 10, "up")]
            for sample in trace:
                sample["bindings"] = {"slider": .5}
            trace[-1]["releaseMotion"] = [dict(elapsed=t, bindings={"slider": .5}) for t in (.02, .08)]
            (folder/(names[slot]+".json")).write_text(json.dumps(trace))
            with patch("builtins.print"):
                entries, _ = read(pts, runs, folder, (indices, np.zeros((len(pts), 1, 3)), 2))
            release = entries["slider-forward"]["releaseFrames"]
            self.assertEqual([r["frame"] for r in release["observed"]], [up+2])
            self.assertEqual(release["missing"], 1)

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

    def test_release_search_and_probes_stop_at_a_reset_inside_the_blue_marker(self):
        runs = [(-1, 0), (0, 1), (1, 2), (2, 4)]
        drag = [point(0, 0, "down"), point(.5, 1), point(.8, 10), point(1, 10, "up")]
        inputs = [("slider", "gesture-1.json", drag, 0, 1)]
        grip = [drag[0], point(1, 0, "up")]
        # Frames 8 and 9 are exact timestamp matches for the two readers
        # but follow a clock reset. Frame 5 is in the original release.
        pts = np.array([0, .12, .62, .85, 1.12, 1.51, 1.03, 1.38, 1.52, 1.57])
        for invalid in (1.03, np.nan, np.inf):
            pts[6] = invalid
            with self.subTest(invalid=invalid):
                self.assertEqual(reader["release_stop"](pts, runs, 4), 6)
                _, frames = reader["sample_drags"](pts, runs, inputs)
                self.assertIn(("slider", "released", 0), frames[5])
                hold = reader["slider_hold"](pts, runs[:2]+runs[3:], grip)
                self.assertEqual(list(hold), [0, 3, 5])
        # Too little material for a timed release. Keep the validated
        # stroke and lift without assigning a frame from a later clock.
        pts[5:7] = [1.20, 1.03]
        entries, frames = reader["sample_drags"](pts, runs, inputs)
        self.assertIn(("slider", "up", 0), frames[4])
        self.assertNotIn("released", entries["slider"]["frames"])
        self.assertLess(max(frames), 6)

    def test_stationary_grip_requires_one_clock_only_from_rest_through_release(self):
        runs = [(-1, 0), (0, 2), (2, 4)]
        grip = [point(0, 0, "down"), point(.7, 0, "up")]
        pts = np.array([2, 0, .1, .5, .8, .8, 1.25, .2])
        self.assertEqual(list(reader["slider_hold"](pts, runs, grip)), [1, 3, 6])
        for idx in (2, 3, 4):
            broken = pts.copy()
            broken[idx] = -.1
            with self.subTest(idx=idx), self.assertRaisesRegex(ValueError, "Discontinuous"):
                reader["slider_hold"](broken, runs, grip)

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
            # The outer line and inner highlight can have equal and
            # opposite contrast. A flat patch at the same mean must fail.
            rim = raised[24*scale:26*scale, 149*scale:153*scale]
            rim[:scale], rim[scale:] = 180, 240
            check(rest, raised, rest, scale)
            rim[:, ::2], rim[:, 1::2] = 180, 240
            with self.assertRaisesRegex(ValueError, "rim"):
                check(rest, raised, rest, scale)
            rim[:] = 180
            with self.assertRaisesRegex(ValueError, "rim"):
                check(rest, bare, rest, scale)
            with self.assertRaisesRegex(ValueError, "rail"):
                check(rest, rest, rest, scale)
            raised[31*scale:39*scale] = 180
            with self.assertRaisesRegex(ValueError, "stripes"):
                check(rest, raised, rest, scale)

    def test_held_spacing_needs_aligned_stripes_and_a_visible_rim(self):
        measure = reader["held_spacing"]
        for scale in (2, 3):
            x = np.arange(320*scale)
            # Light and dark charts have opposite contrast in the measured channel.
            for colors in ([[158, 191, 222], [210]*3], [[29, 65, 93], [40]*3]):
                stripes = np.array(colors, dtype=np.uint8)[(x//(10*scale)) % 2]
                frame = np.tile(stripes, (78*scale, 1, 1))
                self.assertIsNone(measure("switch-off", frame, scale))
                with self.assertRaisesRegex(ValueError, "rim"):
                    measure("picker-repeat-return", frame, scale)
                frame[17*scale, 225*scale:255*scale] = 255
                # Only the top edge on the right moves inward by one point.
                frame[29*scale:31*scale, 259*scale:260*scale] = colors[0]
                self.assertEqual(measure("picker-repeat-return", frame, scale), [39, 40])
                with self.assertRaisesRegex(ValueError, "Misaligned"):
                    measure("picker-repeat-return", np.roll(frame, scale, axis=1), scale)
                frame[47*scale:49*scale] = 128
                with self.assertRaisesRegex(ValueError, "stripe"):
                    measure("picker-repeat-return", frame, scale)

    def test_return_uses_the_visible_fill_even_when_the_drag_stops_short(self):
        measure = reader["held_spacing"]
        for scale in (2, 3):
            x = np.arange(320*scale)
            stripes = np.array([[158, 191, 222], [210]*3], dtype=np.uint8)[(x//(10*scale)) % 2]
            frame = np.tile(stripes, (78*scale, 1, 1))
            # A held return at 196 pt covers the 180 and 210 pt stripes.
            # The 230 pt edge belongs to the unmodified backdrop.
            frame[21*scale, 186*scale:206*scale] = 80
            frame[36*scale:42*scale, 34*scale:196*scale] = [0, 143, 254]
            frame[29*scale:31*scale, 209*scale:210*scale] = [210]*3
            self.assertEqual(measure("slider-repeat-return", frame, scale), [29, 30])
            frame[36*scale:42*scale, 196*scale:200*scale] = [0, 143, 254]
            with self.assertRaisesRegex(ValueError, "bevel"):
                measure("slider-return", frame, scale)
            frame[36*scale:42*scale] = 180
            with self.assertRaisesRegex(ValueError, "rail"):
                measure("slider-return", frame, scale)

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
