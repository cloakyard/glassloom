"""Guard the stationary SwiftUI slider study against stale or invented frames."""
from pathlib import Path
import runpy
import unittest

import numpy as np

reader = runpy.run_path(str(Path(__file__).with_name("measure-slider-retaps.py")))
select = reader["select"]
settings = dict(scale=2, width=402, height=874, sliderRetaps=True, releaseProbe=True,
                reduceMotion=False, reduceTransparency=False)


def events():
    states = dict(slider=.5, sliderEditing=False)
    contacts = []
    origin = 1.
    taps = reader["TAPS"]
    for i, count in enumerate(taps):
        down = dict(phase="down", x=201, y=517, seconds=0, delivered=.002, tapCount=count,
                    origin=origin, bindings=states, pressMotion=[dict(elapsed=.018, bindings=states)])
        last = i+1 == len(taps) or taps[i+1] == 1
        release = [dict(elapsed=.405, bindings=states)] if last else []
        up = dict(phase="up", x=201, y=517, seconds=.066, delivered=.067, bindings=states, releaseMotion=release)
        contacts.append([down, up])
        origin += 1.5 if last else .066
    return contacts


class SliderRetapsTests(unittest.TestCase):
    def test_previous_appearance_can_leave_a_blue_marker_before_launch(self):
        # The dark phone movie opened on the light movie's last release.
        ignored, chosen = select(np.array([11, -1, 0, 0, 0, 0, 1]), np.array([2, -1, 0, 0, 0, 2, 0]),
                                 np.array([22, -1, -1, 0, 0, 0, 0]))
        self.assertEqual(ignored, [0])
        self.assertEqual(chosen, [(2, 0, 0, -1), (3, 0, 0, 0), (5, 0, 2, 0), (6, 1, 0, 0)])

    def test_must_not_stitch_an_internal_restart_or_reverse_sample(self):
        for ids, phases, stamps in [
            ([-1, 0, 1, 0], [-1, 0, 0, 0], [-1, 0, 0, 0]),
            ([-1, 0, 0], [-1, 0, 0], [-1, 2, 1]),
            ([-1, 0, 0], [-1, 0, 1], [-1, 0, 0]),
            ([11, 0, 0], [2, 0, 0], [22, 0, 1]),
        ]:
            with self.subTest(ids=ids, phases=phases), self.assertRaises(ValueError):
                select(np.array(ids), np.array(phases), np.array(stamps))

    def test_zero_input_gap_retains_a_distinct_dispatch_gap(self):
        contacts = events()
        rows = reader["contact_log"](contacts, settings)
        self.assertEqual(rows[3]["inputGapMs"], 0)
        self.assertEqual(rows[3]["dispatchGapMs"], 1)
        contacts[3][0]["origin"] -= .003
        with self.assertRaisesRegex(ValueError, "Overlapping"):
            reader["contact_log"](contacts, settings)

    def test_unstamped_edge_has_no_time_and_interrupted_release_has_no_inferred_pose(self):
        tags = np.zeros((2, 8, 352, 3), dtype=np.uint8)
        tags[:, :4, 68:80] = (0, 255, 255)  # cyan contact 3 (zero based)
        tags[:, 4:, 6:10] = (255, 0, 0)
        tags[1, 4:, 32:44] = (255, 0, 255)
        faces = np.zeros((2, 112, 176, 3), dtype=np.uint8)
        faces[:, :, 52:124] = 255
        faces[1, 54:58, 68:76] = (0, 0, 200)
        report = reader["measure"](tags, faces, [9, 11], events(), settings)
        self.assertEqual(report["contacts"][2]["release"], [])
        self.assertEqual(report["contacts"][3]["press"], [[9, -1, None, 0, 36], [11, 0, 18, 200, 36]])
        self.assertEqual(report["missingStamps"], 17)
        tags[1, 4:, 32:44] = 0
        tags[1, 4:, 44:56] = (255, 0, 255)
        with self.assertRaisesRegex(ValueError, "outside contact clock"):
            reader["measure"](tags, faces, [9, 11], events(), settings)


if __name__ == "__main__":
    unittest.main()
