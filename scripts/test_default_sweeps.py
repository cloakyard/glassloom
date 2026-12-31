"""Fail closed if visible frames, input clocks or return poses are mislabeled."""
from pathlib import Path
import runpy
import unittest

import numpy as np

study = runpy.run_path(str(Path(__file__).with_name("verify-default-sweeps.py")))
grade = study["observations"]


class VisibleSweep(unittest.TestCase):
    def setUp(self):
        # Keep these checks runnable without restoring archived captures.
        steps = [dict(digest=f"{i:064x}") for i in range(33)]
        runs = []
        for hz in (30, 60, 60, 30):
            interval = 1000 / hz
            commands = [[i * interval, i * interval + 1] for i in range(1, 33)]
            reads = [[i * interval + 2, i * interval + 4, study["BASE"]["tag"](i), step["digest"]]
                     for i, step in enumerate(steps)]
            runs.append(dict(hz=hz, commands=commands, reads=reads,
                             settled=reads[-1][1] + 90, digest=steps[-1]["digest"]))
        self.trace = dict(steps=steps, sweeps=runs)
        self.sweep = self.trace["sweeps"][0]

    def test_visible_pixels_must_match_the_observed_tag(self):
        read = self.sweep["reads"][-1]
        read[-1] = self.trace["steps"][0]["digest"]
        with self.assertRaises(AssertionError):
            grade(self.trace)

    def test_slow_poll_is_not_an_invented_frame(self):
        result = grade(self.trace)[0]
        tag = next(i for i in range(1, 32) if i not in result["unseen"])
        self.sweep["reads"] = [read for read in self.sweep["reads"]
                               if read[2] != study["BASE"]["tag"](tag)]
        changed = grade(self.trace)[0]
        self.assertEqual(changed["seen"], result["seen"] - 1)
        self.assertIn(tag, changed["unseen"])

    def test_final_read_must_be_independent(self):
        self.sweep["settled"] = self.sweep["reads"][-1][1]
        with self.assertRaises(AssertionError):
            grade(self.trace)

    def test_reordered_input_fails(self):
        self.sweep["commands"].reverse()
        with self.assertRaises(AssertionError):
            grade(self.trace)

    def test_reversed_observations_fail(self):
        self.sweep["reads"].reverse()
        with self.assertRaises(AssertionError):
            grade(self.trace)

    def test_desktop_clocks_cannot_establish_one_pose_per_frame(self):
        def sample(i):
            return [i+1, i*(1000/30)+1, i, 0, None, i+1, i*30]

        clocks = self.sweep["clocks"] = [[sample(i), sample(i)] for i in range(33)]
        clocks[3][0] = sample(2)  # A frame boundary during a read.
        clocks[5] = clocks[4]  # Two poses between the same counter values.
        clocks[7][0][1] = clocks[7][1][1] = 200  # Predates the input.
        clocks[9][0][1] = clocks[9][1][1] = 320  # Later than the read.
        result = grade(self.trace)[0]
        self.assertEqual(result["composed"]["reads"], 32)
        self.assertEqual(result["composed"]["frames"], 31)
        self.assertEqual(result["composed"]["conflicts"], 1)
        self.assertEqual(result["composed"]["candidate_tags"], 27)
        self.assertEqual(result["displayed"]["reads"], 0)
        self.assertEqual(result["displayed"]["unavailable"], 33)
        self.assertEqual(result["confirmed"]["reads"], 1)
        self.assertEqual(result["confirmed"]["tags"], 0)
        clocks.pop()
        with self.assertRaises(ValueError):
            grade(self.trace)

    def test_window_receipts_require_matching_present_and_advancing_refresh(self):
        receipts = study["dxgi_receipts"]
        stats = [dict(error=-1), dict(present=1, refresh=41), dict(present=3, refresh=42),
                 dict(present=4, refresh=42), dict(present=5, refresh=0)]
        rows = [dict(submitted=i, dxgi=record, earlier=[]) for i, record in enumerate(stats, 1)]
        rows[2]["earlier"] = [dict(present=2, refresh=41)]
        self.assertEqual(receipts(rows), dict(acknowledged=3, distinct_refreshes=1, rereads=1))
        rows[2]["earlier"] = [stats[2]]
        with self.assertRaises(AssertionError):
            receipts(rows)
        rows[2]["earlier"] = []
        rows[2]["submitted"] = 4
        with self.assertRaises(AssertionError):
            receipts(rows)

    def test_first_pose_after_pause_needs_uninterrupted_first_receipts(self):
        check = study["first_after_pause"]
        for step in (1, 9, 25):
            previous = dict(step=step-1, submitted=8, pause=None, dxgi=dict(refresh=50))
            first = dict(verified=True, maxError=0, withinTwo=45)
            row = dict(step=step, submitted=9, pause=dict(id=8, idleUs=400000),
                       dxgi=dict(present=9, refresh=51), earlier=[], observedUs=30000,
                       desktop=dict(retries=0, attempts=[first]))
            self.assertEqual(check([previous, row]), [30000])
            for change in (dict(pause=dict(id=8, idleUs=399999)),
                           dict(pause=dict(id=7, idleUs=400000)),
                           dict(earlier=[previous["dxgi"]]),
                           dict(dxgi=dict(present=9, refresh=50)),
                           dict(desktop=dict(retries=1, attempts=[dict(verified=False), first]))):
                with self.assertRaises(AssertionError):
                    check([previous, row | change])

    def test_rim_motion_residual_uses_the_projected_native_grid(self):
        # An ideal 1× approximation can still differ on the original 2× grid.
        mask = np.zeros((40, 40), dtype=bool)
        mask[10:30, 10:30] = True
        native = np.zeros((33, 40, 40, 3), dtype=np.int16)
        native[2, 20, 30] = 8
        actual = study["box"](native).repeat(2, axis=1).repeat(2, axis=2)
        compare = study["horizontal_rim"]
        self.assertEqual(compare(actual, native, mask)[1], 0)
        bands, error = compare(2 * actual, native, mask)
        self.assertGreater(error, 0)
        np.testing.assert_array_equal(bands[:, 0], [0, error, error])
        with self.assertRaisesRegex(AssertionError, "missing reference motion"):
            study["report_rim"]("light", "gray", bands, error)
        # Equal signed changes on both sides. Motion doubled on the right
        # and absent on the left looks perfect if the ends are pooled.
        native[2, 20, 10] = 8
        bands, _ = compare(2 * actual, native, mask)
        np.testing.assert_array_equal(bands[:, 1] / bands[:, 2], [0, 2, 1])

    def test_wrong_axis_fails_on_horizontal_split(self):
        # The first motion sequence must remain sensitive to direction when
        # the stationary backdrop runs horizontally across the frame.
        frames = np.zeros((33, 208, 240, 3), dtype=np.int16)
        frames[:, 104:] = 200
        for frame, step in zip(frames, study["BASE"]["STEPS"], strict=True):
            x = (step+1)//2
            frame[30:180, 46+x:194+x] = 80
        check = study["BASE"]["trajectory"]
        self.assertEqual(check(frames, "x", True, horizontal=True), 9)
        with self.assertRaises(AssertionError):
            check(frames, "y", True, horizontal=True)

    def test_detect_stale_backdrop_even_with_correct_labels(self):
        colors = np.array([[[44]*3, [146, 50, 116], [31, 92, 117]],
                           [[178]*3, [226, 157, 45], [233, 223, 207]]])
        frames = colors.repeat(104, axis=0).repeat(240, axis=1)[None]
        check = study["BASE"]["horizontal_boundary"]
        check(frames)
        with self.assertRaises(AssertionError):
            check(np.roll(frames, 1, axis=1))
        frames[:, :, :120] = 44
        with self.assertRaises(AssertionError):
            check(frames)

    def test_every_color_receives_all_directions(self):
        axes = study["AXES"]
        paths = [study["rotate"](a) for a in axes]
        self.assertEqual(paths[0], ["x", "y", "xy"])
        for color in zip(*paths, strict=True):
            self.assertCountEqual(color, axes)

    def test_pixel_average_preserves_fractional_values_and_channels(self):
        rgb = np.zeros((2, 2, 4, 3), dtype=np.uint8)
        rgb[1, 1, 3] = [255, 17, 0]
        out = study["box"](rgb)
        self.assertEqual(out.shape, (2, 1, 2, 3))
        np.testing.assert_array_equal(out[1, 0, 1], [63.75, 4.25, 0])
        self.assertEqual(out[0].sum(), 0)


if __name__ == "__main__":
    unittest.main()
