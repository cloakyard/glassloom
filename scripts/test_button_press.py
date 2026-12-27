import json
from pathlib import Path
import runpy
import tempfile
import unittest

import numpy as np

reader = runpy.run_path(str(Path(__file__).with_name("measure-button-press.py")))


def face(scale, span, offset=0):
    row = np.full((320*scale, 3), [57, 143, 164])
    x = (160-span//2+offset)*scale
    row[x:x+span*scale] = [146, 236, 255]
    row[150*scale:170*scale] = 0
    return row.astype(np.uint8)


class ButtonPressTests(unittest.TestCase):
    def test_recorded_exits_preserve_lift_independently_of_actions(self):
        root = Path(__file__).resolve().parents[1] / "evidence/interaction/apple-27/buttons/exits"
        for family in ("iPhone", "iPad"):
            for mode in ("light", "dark"):
                data = json.loads((root / f"{family}-{mode}.json").read_text())
                self.assertEqual(data["conditions"]["backdrop"], mode)
                self.assertEqual(len(data["gestures"]), 8)
                for i, g in enumerate(data["gestures"]):
                    with self.subTest(family=family, mode=mode, i=i):
                        self.assertNotIn("excluded", g)
                        trace = dict(firstMove=g["firstMoveMs"]/1000, duration=g["durationMs"]/1000,
                                     samples=g["samples"])
                        for k, v in reader["exit_metadata"](i, mode, g, trace, g["rest"]).items():
                            self.assertEqual(g[k], v)
                        self.assertEqual(g["actions"], int(i % 4 == 0 or family == "iPhone"))
                        self.assertGreaterEqual(g["dragged"] - g["rest"], 14)
                        self.assertAlmostEqual(g["last"], g["rest"], delta=.5)
                        self.assertTrue(g["press"] and g["release"])

    def test_exit_reader_rejects_a_swapped_path_or_hold(self):
        trace = dict(firstMove=.23, duration=1.3, samples=28)
        for i, mode in ((2, "light"), (3, "dark"), (7, "light")):
            with self.assertRaises(ValueError):
                reader["exit_metadata"](i, mode, dict(dx=124.5, dy=0, actions=0), trace, 122)

    def test_isolated_holds_reset_the_clock_and_require_complete_releases(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            row = np.concatenate([face(2, span) for span in (62, 120, 220)])
            ids = np.repeat(np.arange(18), 2)
            durations = [50, 95, 155, 230, 350, 500] * 3
            for i, ms in enumerate(durations):
                press = dict(phase="down", y=450 + reader["OFFSETS"][i//6],
                             origin=100+i*2, delivered=.001, bindings=dict(actions=i),
                             pressMotion=[dict(elapsed=.017)])
                release = dict(phase="up", delivered=.001+ms/1000, bindings=dict(actions=i+1),
                               releaseMotion=[dict(elapsed=.41, bindings=dict(actions=i+1))])
                path = root/f"gesture-{i+1}.json"
                path.write_text(json.dumps([press, release]))

            def measure():
                return reader["retaps"](root, dict(scale=2, height=900, fixture="dwell"),
                                        np.array([-1]+[0, 2]*18), np.zeros(37, dtype=int),
                                        np.array([row]*37), np.r_[-1, ids])["groups"]

            groups = measure()
            self.assertEqual([g["rest"] for g in groups], [62]*6+[120]*6+[220]*6)
            for group, ms in zip(groups, durations):
                tap, = group["taps"]
                self.assertEqual((tap["down"], tap["up"]), (0, ms))
                self.assertEqual(tap["release"], [[410, group["rest"]]])
            release["releaseMotion"][0]["elapsed"] = .05
            path.write_text(json.dumps([press, release]))
            with self.assertRaisesRegex(ValueError, "Incomplete release"):
                measure()

    def test_two_shoulders_exclude_the_label(self):
        for scale in (2, 3):
            for span in (62, 78, 120, 136, 220, 236):
                self.assertEqual(reader["width"](face(scale, span), scale), span)
            for row in (face(scale, 120, 20), face(scale, 318), np.zeros((320*scale, 3))):
                with self.assertRaises(ValueError):
                    reader["width"](row, scale)

    def test_repeated_and_missing_frames_keep_their_own_clocks(self):
        rows = [face(2, w) for w in (62, 66, 66, 78)]
        clock = [{"elapsed": ms/1000} for ms in (17, 33, 50, 67)]
        self.assertEqual(reader["readings"](rows, 2, [-1, 1, 1, 3], clock), [[33, 66], [67, 78]])
        for bad in ([0, 1, 2, 4], [0, 1, 3, 2]):
            with self.assertRaises(ValueError):
                reader["readings"](rows, 2, bad, clock)

    def test_rapid_contacts_keep_independent_clocks_if_a_press_frame_is_lost(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            colors, stamps, ids, lines = [], [], [], []
            r = face(2, 62)
            def frame(i, phase, stamp):
                colors.append(phase)
                stamps.append(stamp)
                ids.append(i)
                lines.append(np.concatenate([r, r, r]))
            frame(-1, -1, -1)
            for i in range(18):
                y = 450 + reader["OFFSETS"][i//6]
                press = dict(phase="down", y=y, origin=10+i*.062, delivered=.001,
                             bindings=dict(actions=i), pressMotion=[dict(elapsed=.02)])
                release = dict(phase="up", delivered=.061, bindings=dict(actions=i+1), releaseMotion=[])
                if i != 2:
                    frame(i, 0, 0)
                if i % 6 in (0, 2, 5):
                    release["releaseMotion"] = [dict(elapsed=.018, bindings=dict(actions=i+1))]
                    frame(i, 2, 0)
                    frame(i, 2, 0)
                (root/f"gesture-{i+1}.json").write_text(json.dumps([press, release]))

            def measure():
                return reader["retaps"](root, dict(scale=2, height=900), np.array(colors),
                                        np.array(stamps), np.array(lines), np.array(ids))["groups"]
            groups = measure()
            self.assertEqual([len(g["taps"]) for g in groups], [1, 2, 3]*3)
            first, second = groups[1]["taps"]
            self.assertEqual(second["down"]-first["up"], 2)
            self.assertEqual(first["release"], [])
            self.assertEqual(second["press"], [])
            self.assertEqual(second["release"], [[18, 62]])
            release["bindings"]["actions"] = 17
            (root/"gesture-18.json").write_text(json.dumps([press, release]))
            with self.assertRaisesRegex(ValueError, "action count"):
                measure()
