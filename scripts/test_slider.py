"""Exercise the slider graders with known bad captures and interrupted input."""
import json
import runpy
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

scripts = Path(__file__).resolve().parent
evidence = scripts.parent/"evidence/interaction/slider"
linux = runpy.run_path(str(scripts/"verify-slider-linux.py"))
mac = runpy.run_path(str(scripts/"verify-slider.py"))


class CalibrationTests(unittest.TestCase):
    check = runpy.run_path(str(scripts/"verify-calibration-motion.py"))

    def test_profile_can_exceed_the_native_range_without_weakening_native_checks(self):
        path = self.check["STUDY"] / "edited.png"
        with Image.open(path) as image:
            live = self.check["lanes"](np.asarray(image.convert("RGB")))[2]
        with self.assertRaisesRegex(AssertionError, "Invalid thumb width"):
            self.check["thumb_row"](live[32])
        result = self.check["measure"](path, "light")
        self.assertEqual(result["live"]["width_pt"], 37.)
        self.assertEqual(result["live"]["width_delta_pt"], 8.5)

    def test_requires_unscaled_recordings_in_the_correct_appearance(self):
        with self.assertRaisesRegex(ValueError, "2×"):
            self.check["lanes"](np.zeros((658, 930, 3), dtype=np.uint8))
        with self.assertRaisesRegex(ValueError, "No exact swiftui"):
            self.check["measure"](self.check["STUDY"] / "dark.png", "light")


class TrackingTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)/"both"
        shutil.copytree(evidence/"tracking/first/light/both", self.path)
        self.check = runpy.run_path(str(scripts/"verify-slider-tracking.py"))["checked"]

    def test_correct_value_but_stale_still(self):
        shutil.copyfile(evidence/"tracking/before/light/both/settled.png", self.path/"settled.png")
        with self.assertRaisesRegex(AssertionError, "Stale final still"):
            self.check(self.path, "light", "both")

    def test_ordered_double_requires_the_real_depth_and_every_accepted_hint(self):
        check = runpy.run_path(str(scripts/"verify-slider-tracking.py"))["check_request_policy"]
        for mode, limit in [("both", 2), ("double", 2), ("normal", 3), ("layer", 3),
                            ("smooth", 3), ("smooth-double", 2)]:
            check(dict(drawable_limit=limit, declined=0), mode, True)
            for invalid in [dict(declined=0), dict(drawable_limit=5-limit, declined=0),
                            dict(drawable_limit=float(limit), declined=0),
                            dict(drawable_limit=limit, declined=1), dict(drawable_limit=limit, declined=45)]:
                with self.subTest(mode=mode, info=invalid), self.assertRaises(AssertionError):
                    check(invalid, mode, True)

    def test_historical_double_buffer_must_decline_extra_requests(self):
        trace = self.path/"timeline.json"
        data = json.loads(trace.read_text())
        for field, value, error in [("declined", 0, "Unexpected request policy"),
                                    ("changes", 46, "Missing or repeated edits")]:
            with self.subTest(field=field):
                trace.write_text(json.dumps({**data, field: value}))
                with self.assertRaisesRegex(AssertionError, error):
                    self.check(self.path, "light", "both")


class TravelTests(unittest.TestCase):
    def test_fresh_and_repacked_travel_require_the_measured_depth_at_every_launch(self):
        travel = runpy.run_path(str(scripts/"verify-slider-travel.py"))
        verify = travel["verify"]
        source = evidence.parent/"apple-27/slider-pacing/continuous"
        recorded = json.loads((source/"results.json").read_text())
        self.assertEqual(verify(source, recorded=recorded), recorded)
        with self.assertRaisesRegex(AssertionError, "drawable count"):
            verify(source)
        # Add synthetic depth fields only to a private copy of the old fixture.
        limits = {"normal": 3, "layer": 3, "smooth": 3, "smooth-double": 2}
        with tempfile.TemporaryDirectory() as tmp:
            trial, packed = Path(tmp)/"trial", Path(tmp)/"packed"
            shutil.copytree(source, trial)
            for mode, limit in limits.items():
                for path in trial.glob(f"*/*/{mode}/timeline.json"):
                    info = json.loads(path.read_text())
                    path.write_text(json.dumps(dict(info, drawable_limit=limit)))
            report = verify(trial)
            self.assertEqual(report, dict(recorded, drawable_limits=limits))
            travel["pack"](trial, packed, report)
            self.assertEqual(verify(packed, recorded=report), report)
            path = packed/"reverse/dark/smooth-double/timeline.json"
            info = json.loads(path.read_text())
            del info["drawable_limit"]
            for bad in (info, dict(info, drawable_limit=3)):
                path.write_text(json.dumps(bad))
                with self.assertRaisesRegex(AssertionError, "drawable count"):
                    verify(packed, recorded=report)

    def test_missing_lift_is_unobserved_even_with_the_right_final_value_and_still(self):
        folder = evidence.parent/"apple-27/slider-return/interrupted/first/light/normal"
        tracking = runpy.run_path(str(scripts/"verify-slider-tracking.py"))
        info = tracking["receipt"](folder, "light", "normal")
        self.assertEqual(tracking["snapshot"](folder, info), (19., 0.))
        self.assertEqual(info["changes"], 45)
        with self.assertRaisesRegex(AssertionError, "No frame after command.*lift"):
            tracking["checked"](folder, "light", "normal")

    def test_measurement_rows_match_the_original_and_reject_stale_or_missing_pixels(self):
        checked = runpy.run_path(str(scripts/"verify-slider-tracking.py"))["checked"]
        source = evidence/"travel/first/light/smooth"
        original, row = checked(source, "light", "smooth")
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory)
            for name in ("timeline.json", "settled.png"):
                shutil.copyfile(source/name, dest/name)
            pixels = dest/"sections.png"
            Image.fromarray(original.rows).save(pixels)
            compact, result = checked(dest, "light", "smooth")
            self.assertEqual(result, row)
            self.assertIsNone(compact.frames)
            np.testing.assert_array_equal(original.center, compact.center)
            np.testing.assert_array_equal(original.width, compact.width)
            Image.fromarray(original.rows[:-1]).save(pixels)
            with self.assertRaisesRegex(AssertionError, "Invalid motion rows"):
                checked(dest, "light", "smooth")
            stale = original.rows.copy()
            stale[-1] = original.rows[original.center.argmax()]
            Image.fromarray(stale).save(pixels)
            with self.assertRaisesRegex(AssertionError, "Wrong settled center|Stale stream"):
                checked(dest, "light", "smooth")


    def test_smooth_and_fallback_cannot_exchange_recordings(self):
        travel = runpy.run_path(str(scripts/"verify-slider-travel.py"))
        for mode, other in [("smooth", "smooth-double"), ("smooth-double", "smooth")]:
            with self.subTest(mode=mode):
                folder = evidence/"travel/first/light"/mode
                run, _ = travel["tracking"]["checked"](folder, "light", mode)
                travel["intermediate"](run, mode, legacy=True)
                if mode == "smooth-double":
                    with self.assertRaisesRegex(AssertionError, "Missing intermediate"):
                        travel["intermediate"](run, mode)
                else:
                    travel["intermediate"](run, "smooth-double")
                with self.assertRaisesRegex(AssertionError, "Unexpected smoothing|Missing intermediate"):
                    travel["intermediate"](run, other, legacy=True)


class SliderTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)/"wayland-2"
        shutil.copytree(evidence/"linux/light/wayland-2", self.path)

    def check_pointer(self):
        return linux["pointer_steps"](self.path, "wayland", 2)

    def test_late_wayland_drag_fails_even_when_release_recovers(self):
        path = evidence/"linux/late/dark/wayland-1"
        self.assertEqual(linux["measure"](path, "settled", 1, 60)[0], 205)
        for i in (0, 1):
            self.assertEqual(linux["measure"](path, f"right-{i}", 1, 55)[0], 192.5)
        with self.assertRaisesRegex(AssertionError, "right-0"):
            linux["motion"](path, 1)

    def test_installed_x11_reversal_can_lag_twice_and_still_settle(self):
        path = evidence/"linux/late-consumer/dark/x11-2"
        self.assertEqual([linux["silhouette"](path, f"left-{i}", 2)[0] for i in range(2)], [130, 105])
        self.assertEqual([linux["silhouette"](path, f"right-{i}", 2)[0] for i in range(3)], [180, 192.5, 205])
        self.assertEqual(linux["measure"](path, "settled", 2, 60)[0], 205)
        with self.assertRaisesRegex(AssertionError, "left-0"):
            linux["motion"](path, 2)

    def test_light_single_density_window_can_miss_the_first_return(self):
        path = evidence/"linux/late-consumer/light/x11-1"
        self.assertEqual(linux["silhouette"](path, "right-0", 1)[0], 192.5)
        self.assertEqual(linux["measure"](path, "right-1", 1, 60)[0], 205)
        self.assertEqual(linux["measure"](path, "settled", 1, 60)[0], 205)
        with self.assertRaisesRegex(AssertionError, "right-0"):
            linux["motion"](path, 1)

    def test_delayed_linux_frames_cannot_pass_on_final_value_alone(self):
        late = scripts.parent/"evidence/installation/0.1/registry-shared/late"
        wayland = late/"wayland-2"
        with self.assertRaisesRegex(AssertionError, "escape"):
            linux["pointer_steps"](wayland, "wayland", 2)
        self.assertEqual(linux["measure"](wayland, "late-up", 2, 35)[1], 17)
        for path, previous, first_correct in [(wayland, 30, 2), (late/"x11-2", 25, 1)]:
            with self.subTest(path=path):
                with self.assertRaisesRegex(AssertionError, "left-0"):
                    linux["motion"](path, 2)
                for i in range(first_correct):
                    linux["measure"](path, f"left-{i}", 2, previous)
                linux["measure"](path, f"left-{first_correct}", 2, 20)
                linux["measure"](path, "settled", 2, 60)

    def test_installed_slider_compares_stable_results_after_motion_grading(self):
        report = json.loads((evidence/"linux/light/results.json").read_text())
        contract = linux["stable_results"]
        expected = contract(report)
        run = report["runs"]["wayland-2"]
        drag = run["motion"]["drags"]["left"]
        drag["capture_intervals_ms"][0][0] += .5
        drag["width_pt"][0] -= 1
        run["pointer"]["frames"]["return"]["width_at_cut_pt"] += .5
        self.assertEqual(contract(report), expected)
        drag["width_pt"][-1] += 1
        self.assertNotEqual(contract(report), expected)
        drag["width_pt"][-1] -= 1
        run["steps"]["maximum"]["focused"] = False
        self.assertNotEqual(contract(report), expected)

    def test_03_linux_starters_keep_half_point_positions_at_both_scales(self):
        for appearance in ("light", "dark"):
            folder = evidence/"linux/0.3"/appearance
            report = linux["verify"](folder, appearance)
            self.assertEqual(report, json.loads((folder/"results.json").read_text()))
            for backend, run in report["runs"].items():
                for name, step in run["steps"].items():
                    with self.subTest(appearance=appearance, backend=backend, step=name):
                        self.assertEqual(step["center_x_pt"], 55 + 2.5 * step["value"])

    def test_registry_rejects_wrong_appearance_at_the_same_slider_value(self):
        controls = scripts.parent/"evidence/installation/0.1/registry-linux/control"
        actual = self.path.parent/"actual"
        shutil.copytree(controls/"light", actual)
        # Both images show the same minimum value with the same thumb position.
        still = Path("wayland-2/minimum.png")
        shutil.copyfile(controls/"dark"/still, actual/still)
        with self.assertRaisesRegex(ValueError, "wayland-2/minimum.png"):
            linux["compare_pixels"](actual, controls/"light")

    def test_wayland_hand_is_not_the_white_thumb(self):
        frames = self.check_pointer()["frames"]
        self.assertLess(frames["return"]["upper_white_area_pt2"], 10)
        self.assertGreater(frames["escape"]["upper_white_area_pt2"], 80)

    def test_stuck_lens_after_escape(self):
        shutil.copyfile(self.path/"return.png", self.path/"escape.png")
        with self.assertRaises(AssertionError):
            self.check_pointer()

    def test_stale_frame_after_release(self):
        shutil.copyfile(self.path/"late-up.png", self.path/"release.png")
        with self.assertRaises(AssertionError):
            self.check_pointer()

    def test_late_move_must_not_edit_even_if_final_value_matches(self):
        trace = self.path/"pointer.json"
        report = json.loads(trace.read_text())
        next(e for e in report["events"] if e["event"] == "late-move")["value"] = 80
        trace.write_text(json.dumps(report))
        with self.assertRaises(AssertionError):
            self.check_pointer()

    def test_mac_rejects_a_single_phase_regression(self):
        report = json.loads((evidence/"macos/slider.json").read_text())
        current = report["interior_mae"]
        previous = report["previous_interior_mae"]
        mac["verify_lens"](current, previous)
        for phase in previous:
            with self.subTest(phase=phase), self.assertRaises(AssertionError):
                mac["verify_lens"]({**current, phase: previous[phase]}, previous)

    def test_linux_rejects_a_held_thumb_substituted_for_recoil(self):
        for index in (2, 3):
            shutil.copyfile(self.path/"left-4.png", self.path/f"left-{index}.png")
        with self.assertRaisesRegex(AssertionError, "missing recoil"):
            linux["motion"](self.path, 2)

    def test_linux_rejects_late_captures(self):
        path = self.path/"motion.json"
        trace = json.loads(path.read_text())
        trace["samples"][0]["shots"][0] = [400, 460]
        path.write_text(json.dumps(trace))
        with self.assertRaises(AssertionError):
            linux["motion"](self.path, 2)

    def test_mac_rejects_an_instant_release_despite_correct_endpoint(self):
        grading = runpy.run_path(str(scripts/"verify-slider-motion.py"))
        runs = [grading["Recording"](evidence/"motion/light"/app, "light") for app in ("swiftui", "gpui")]
        gpui = runs[1]
        start = gpui.events["release"][0]
        gpui.width[(gpui.times >= start) & (gpui.times < start + 200)] = 19
        with self.assertRaisesRegex(AssertionError, "snapped"):
            grading["score"](runs)

    def test_mac_rejects_a_missing_reversal(self):
        grading = runpy.run_path(str(scripts/"verify-slider-motion.py"))
        shutil.copy(evidence/"motion/dark/gpui/timeline.json", self.path)
        shutil.copy(evidence/"motion/dark/gpui/frames.webp", self.path)
        path = self.path/"timeline.json"
        timeline = json.loads(path.read_text())
        timeline["events"][5]["to"] = 216
        path.write_text(json.dumps(timeline))
        with self.assertRaises(AssertionError):
            grading["Recording"](self.path, "dark")
