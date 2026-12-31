"""A correct final tray cannot hide missing frames, actions or an incorrect input sequence."""
import json
from pathlib import Path
import runpy
import unittest

grade = runpy.run_path(str(Path(__file__).with_name("check-swipe-motion")))


class FullSwipeReplay(unittest.TestCase):
    def setUp(self):
        self.model = grade["MODELS"][0]
        path = grade["SAVED"] / "full"
        self.native, self.web = (json.loads((path / kind / (self.model + ".json")).read_text())
                                 for kind in ("swiftui", "web"))
        self.row = next(row for row in self.web["records"] if row["actions"])

    def reject(self, reason):
        with self.assertRaisesRegex(ValueError, reason):
            grade["verify_full"](self.native, self.web, self.model)

    def test_duplicate_activation(self):
        self.row["actions"] *= 2
        self.reject("wrong action")

    def test_retracted_callback(self):
        self.row["samples"][2][2] = 2
        self.reject("callback history")

    def test_eager_close_with_correct_action(self):
        self.row["samples"][0][1] = 0
        self.reject("discontinuity")

    def test_disabled_tray_still_visible(self):
        self.row["end"][1] = False
        self.reject("wrong landing")

    def test_layout_swapped_after_reset(self):
        self.web["records"][-1]["width"] = 360
        self.reject("input or layout")

    def test_incomplete_native_run(self):
        self.native["samples"].pop()
        with self.assertRaisesRegex(ValueError, "Incomplete native"):
            grade["normalize_full"](self.native)


class PairedFullReplay(unittest.TestCase):
    def setUp(self):
        self.model = grade["MODELS"][0]
        path = grade["SAVED"] / "paired"
        self.native, self.web = (json.loads((path / kind / (self.model + ".json")).read_text())
                                 for kind in ("swiftui", "web"))
        self.flick = len(grade["PAIRED_HOLDS"])
        self.rows = self.web["records"]

    def reject(self, reason):
        with self.assertRaisesRegex(ValueError, reason):
            grade["verify_full"](self.native, self.web, self.model, paired=True)

    def test_stationary_calibration_moved(self):
        self.rows[0]["samples"][2][1] = 4
        self.reject("calibration")

    def test_inner_action_ran(self):
        self.rows[self.flick+4]["actions"] = ["flag"]
        self.reject("wrong action")

    def test_dropped_inner_button(self):
        self.rows[self.flick]["buttons"].pop()
        self.reject("landing")

    def test_missing_last_movement(self):
        self.rows[self.flick]["moves"].pop()
        self.reject("movement history")

    def test_duplicated_default_speed(self):
        self.rows[self.flick+len(grade["PAIRED_FLICKS"])] = self.rows[self.flick]
        self.reject("faster swipe")

    def test_wrong_trajectory_with_correct_action(self):
        self.rows[self.flick+4]["samples"][4][1] += 90
        self.reject("large error")

    def test_cold_gap_during_actual_motion(self):
        samples = self.rows[self.flick]["samples"]
        samples[:] = [samples[0]] + [point for point in samples if point[0] > 330]
        self.reject("Too few")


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

    def test_suite_rejects_mixed_or_duplicate_launches(self):
        complete = {"variant": "wide", "index": 18, "records": self.rows[:18]}
        other = dict(complete, variant="single")
        partial = dict(complete, records=self.rows[:17])
        select = grade["suite_records"]
        self.assertIs(select([other, complete], "wide", 18), complete["records"])
        for packets in ([other], [complete, complete], [partial], [dict(partial, index=17)]):
            with self.assertRaisesRegex(ValueError, "one complete wide"):
                select(packets, "wide", 18)

    def test_wide_action_identity(self):
        path = grade["SAVED"] / "speed" / "wide"
        native, web = (json.loads((path / kind / (self.model + ".json")).read_text())
                       for kind in ("swiftui", "web"))
        web["records"][0]["buttons"] = ["Later"]
        with self.assertRaisesRegex(ValueError, "changed actions"):
            grade["verify_speed"](native, web, self.model, wide=True)

    def test_native_repeat_changed_stop(self):
        path = grade["SAVED"] / "speed" / "wide"
        native, repeat = (json.loads((path / kind / (self.model + ".json")).read_text())
                          for kind in ("swiftui", "repeat"))
        repeat["samples"][0][-1][1] += 20
        with self.assertRaisesRegex(ValueError, "changed native destination"):
            grade["compare_wide_repeat"](native, repeat, self.model)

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


class IntermediateHold(unittest.TestCase):
    def check(self, times):
        row = dict(events=[[t, t, x] for t, x in times],
                   frames=[[t, -140.75*min(t/700, 1)] for t in range(0, 981, 20)])
        grade["contact_trace"](row, 2, 0, False, grade["HOLDS"])

    def test_final_pause(self):
        self.check([(0, 195), (150, 170), (250, 95), (350, 95)])

    def test_native_pixel_stops_at_original_checkpoint(self):
        # The later frame is at rest. It must not rescue a late landing.
        for model, position, passes in [("iPhone-17", -139.73, True), ("iPhone-17", -139.66, False),
                                        ("iPad-A16", -139.93, False), ("iPad-A16", -140, True)]:
            origin, span = grade["NATIVE_STOPS"][model]
            row = dict(events=[[t, t, x] for t, x in [(0, 195), (150, 170), (250, 95), (350, 95)]],
                       frames=[[t, origin-span*min(t/1030, 1)] for t in range(0, 1031, 10)])
            row["frames"][97][1] = origin + position
            with self.subTest(model=model, position=position):
                args = (row, 2, origin, False, grade["HOLDS"])
                if passes:
                    grade["contact_trace"](*args, span=span)
                else:
                    with self.assertRaisesRegex(ValueError, r"lift \+620.00 ms"):
                        grade["contact_trace"](*args, span=span)
                row["frames"] = row["frames"][:97]
                with self.assertRaisesRegex(ValueError, "Missing contact"):
                    grade["contact_trace"](*args, span=span)

    def test_slow_drag_or_regrip_with_same_lift_time(self):
        for move in [[(330, 100)], [(250, 95), (315, 105), (330, 95)]]:
            with self.subTest(move=move), self.assertRaisesRegex(ValueError, "final hold"):
                self.check([(0, 195), (150, 170), *move, (350, 95)])


class ContactReplay(unittest.TestCase):
    def setUp(self):
        source = grade["SAVED"] / "contact" / "baseline" / "iPhone-17.json"
        self.row = json.loads(source.read_text())["records"][0]

    def reject(self, reason, index=0):
        with self.assertRaisesRegex(ValueError, reason):
            grade["contact_trace"](self.row, index, 0, True)

    def test_swapped_speed_even_with_correct_destination(self):
        self.reject("travel or lift", index=2)

    def test_missing_intermediate_touch(self):
        self.row["events"] = self.row["events"][:1] + self.row["events"][-1:]
        self.reject("Incomplete contact")

    def test_delivery_before_sample(self):
        self.row["events"][1][1] = self.row["events"][1][0]-10
        self.reject("travel or lift")

    def test_skipped_lift_frames(self):
        up = self.row["events"][-1][0]
        self.row["frames"] = [frame for frame in self.row["frames"] if abs(frame[0]-up) > 50]
        self.reject("Missing contact")

    def test_reversal_between_callbacks(self):
        self.row["before"], self.row["launch"] = -40, -32
        self.reject("direction")

    def test_stale_action(self):
        self.row["actions"].append("Flag")
        self.reject("action")

    def test_fake_pointer(self):
        self.row["trusted"] = False
        self.reject("delivery")

    def test_invalid_release_frame(self):
        self.row["frames"][12][1] = float("nan")
        self.reject("Invalid contact")


class ContactSweep(unittest.TestCase):
    def setUp(self):
        source = grade["SAVED"] / "contact" / "sweep" / "baseline" / "iPad-A16.json"
        self.rows = json.loads(source.read_text())["records"]

    def test_short_and_long_share_the_clock_but_not_travel(self):
        # Both 76 and 128 pt pulls last 200 ms, including the initial hold.
        for index, other in ((8, 10), (11, 9)):
            with self.assertRaisesRegex(ValueError, "travel or lift"):
                grade["contact_trace"](self.rows[index], other, 0, True, grade["SWEEP"])

    def test_reverse_order_preserves_each_pair(self):
        for index, row in enumerate(self.rows):
            opposite = len(self.rows) - 2 - index + 2 * (index % 2)
            grade["contact_trace"](row, opposite, 0, True, grade["SWEEP"])

    def test_report_unsettled_reference_separately_from_web(self):
        source = grade["SAVED"] / "contact" / "sweep" / "swiftui" / "iPad-A16.json"
        row = json.loads(source.read_text())["samples"][9]
        row["frames"][-1][1] = 18.89
        with self.assertRaisesRegex(ValueError, r"SwiftUI row at lift .* -1\.11 pt"):
            grade["contact_trace"](row, 9, 20, False, grade["SWEEP"])
        self.rows[0]["frames"][0][1] = 1.01
        with self.assertRaisesRegex(ValueError, r"Web row at lift .* 1\.01 pt"):
            grade["contact_trace"](self.rows[0], 0, 0, True, grade["SWEEP"])

    def test_visible_but_inert_tray(self):
        self.rows[0]["end"][2] = True
        with self.assertRaisesRegex(ValueError, "action"):
            grade["contact_trace"](self.rows[0], 0, 0, True, grade["SWEEP"])

    def test_reject_recorded_gap_even_after_correct_landing(self):
        source = grade["SAVED"] / "contact" / "sweep" / "rejected" / "iPhone-17.json"
        skipped = json.loads(source.read_text())["records"][10]
        self.assertTrue(skipped["end"][0])
        with self.assertRaisesRegex(ValueError, "Missing contact or release frames"):
            grade["contact_trace"](skipped, 10, 0, True, grade["SWEEP"])
