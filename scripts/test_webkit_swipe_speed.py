"""A correct final tray cannot hide missing frames, actions or an incorrect input sequence."""
import json
from pathlib import Path
import runpy
import unittest

grade = runpy.run_path(str(Path(__file__).with_name("check-swipe-motion")))


class SwipeSpeedReplay(unittest.TestCase):
    def setUp(self):
        self.model = grade["MODELS"][0]
        path = grade["SAVED"] / "speed"
        self.native = json.loads((path / "swiftui" / (self.model + ".json")).read_text())
        self.web = json.loads((path / "web" / (self.model + ".json")).read_text())
        self.rows = self.web["records"]

    def reject(self, reason):
        with self.assertRaisesRegex(ValueError, reason):
            grade["verify_speed"](self.native, self.web, self.model)

    def test_duplicate_speed(self):
        self.rows[11:15] = self.rows[7:11]
        self.native["samples"][11:15] = self.native["samples"][7:11]
        self.reject("faster swipe")

    def test_held_instead_of_moving(self):
        self.rows[7]["up"] += 120
        self.reject("hold interval")

    def test_truncated_touch_path(self):
        self.rows[7]["moves"] = self.rows[7]["moves"][:1]
        self.reject("touch history")

    def test_stale_action(self):
        self.rows[8]["actions"].append("read")
        self.reject("changed actions")

    def test_missing_flag(self):
        self.rows[7]["buttons"].pop()
        self.reject("changed actions")

    def test_before_lift(self):
        self.rows[7]["samples"][0][0] = -1
        self.reject("incomplete swipe")

    def test_late_jump_with_correct_landing(self):
        samples = self.rows[7]["samples"]
        samples[len(samples)//3][1] += 180
        self.reject("motion limit")

    def test_common_clock_skips_gaps_in_either_build(self):
        times = grade["release_times"]([[0, 1], [100, 2]], [[120, 2], [190, 3]])
        self.assertEqual(times[:5], [0, 100, 110, 120, 190])
        self.assertEqual(times[-1], 600)
        with self.assertRaisesRegex(ValueError, "Too few"):
            grade["release_times"]([[0, 1], [300, 2]])
