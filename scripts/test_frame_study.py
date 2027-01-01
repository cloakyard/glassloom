"""Guard event identity, p95 and pacing calculations using a deterministic clock."""
import unittest
from unittest.mock import Mock, patch

from frame_study import capture_case, cases, check_budget, check_pacing, compare_policies, grade, p95
from presentation_trace import wheel_schedule, window_restart
from resize_study import measure, sequence


class Frames(unittest.TestCase):
    def setUp(self):
        self.case = dict(width=1920, count=8, mode="shared", hz=60)
        self.rows = [dict(encoded=i*1000/60+1, presented=i*1000/60+15, completed=True,
                          gpu_ms=2, x=-2*i, width=1920, height=1080) for i in range(1, 145)]
        self.trace = dict(case=self.case.copy(), key=True, max_hz=120, scale=2, end=3900,
                          appearance="NSAppearanceNameAqua", reduce_transparency=False,
                          increase_contrast=False, updates=[[i, i*1000/60, True] for i in range(1, 145)],
                          drawables=self.rows)

    def report(self):
        return grade(self.trace, **self.case)

    def add_render_trace(self):
        for row in self.rows:
            row.update(gpu_start=row["encoded"]+1, gpu_end=row["encoded"]+3,
                       drawable_wait_ms=.2, confirmed_redraws=False, synchronized=True, limit=3,
                       lenses=1, copies=1, copied_pixels=4096)

    def test_matrix(self):
        self.assertEqual(len(set(cases())), 32)
        self.assertEqual(p95(range(1, 121)), 114)
        r = self.report()
        self.assertEqual((r["presented"], r["gpu_p95_ms"], r["latency_p95_ms"]), (120, 2, 15))
        self.assertEqual((r["delivered_hz"], r["estimated_missed_slots"], r["idle_submissions"]), (60, 0, 0))

    def test_repeat_and_idle_submission(self):
        self.rows.append(dict(self.rows[-1], encoded=3100, presented=3120))
        r = self.report()
        self.assertEqual((r["submissions"], r["presented"], r["idle_submissions"]), (121, 120, 1))
        self.assertEqual(r["delivered_hz"], 60)

    @patch.dict("os.environ", GLASS_FRAME_WHEEL="holds")
    @patch("frame_study.subprocess.run")
    def test_five_holds_require_an_explicit_wheel_study(self, run):
        path = Mock()
        path.read_text.return_value = "{}"
        args = path, "probe", 1920, 24, "independent", 120
        for options, value in [({}, "0"), (dict(wheel=True), "1"), (dict(wheel=True, holds=True), "holds"),
                               (dict(wheel=True, holds=True, layer="ordered"), "holds")]:
            capture_case(*args, **options)
            self.assertEqual(run.call_args.kwargs["env"]["GLASS_FRAME_WHEEL"], value)
        for options in ({}, dict(wheel=True, layer="queued"), dict(wheel=True, restart_ms=100)):
            with self.assertRaisesRegex(ValueError, "Five holds"):
                capture_case(*args, holds=True, **options)

    @patch("frame_study.subprocess.run")
    def test_reject_old_display_links_before_launch(self, run):
        for options in (dict(link=1), dict(link=2), dict(wheel=True, layer="1"),
                        dict(wheel=True, layer="queued"), dict(wheel=True, layer="recreate"),
                        dict(layer="ordered"), dict(layer="ordered", wheel=True, pacing="confirmed"),
                        dict(wheel=True, restart_ms=3000)):
            with self.subTest(options=options), self.assertRaises(ValueError):
                capture_case(Mock(), "probe", 1920, 24, "travel", 60, **options)
        run.assert_not_called()

    @patch.dict("os.environ", GLASS_FRAME_SCHEDULE="display")
    @patch("frame_study.subprocess.run")
    def test_ordered_restart_scheduling_is_opt_in(self, run):
        path = Mock()
        args = path, "probe", 1920, 24, "travel-shared", 60
        options = dict(wheel=True, layer="ordered", restart_ms=3000)
        path.read_text.return_value = "{}"
        capture_case(*args, **options)
        self.assertNotIn("GLASS_FRAME_SCHEDULE", run.call_args.kwargs["env"])
        with self.assertRaisesRegex(ValueError, "instrumentation"):
            capture_case(*args, **options, schedule=True)
        path.read_text.return_value = '{"window_open_ms":-450}'
        capture_case(*args, **options, schedule=True)
        self.assertEqual(run.call_args.kwargs["env"]["GLASS_FRAME_SCHEDULE"], "1")
        for change in (dict(layer="queued"), dict(restart_ms=None), dict(pacing="confirmed"), dict(link=1)):
            with self.assertRaisesRegex(ValueError, "standard ordered restart"):
                capture_case(*args, **dict(options, **change), schedule=True)

    def test_mismatched_display_reports_the_unrounded_decision(self):
        from base64 import b64encode

        strip = b64encode(bytes(range(176)) * 4)
        trace = dict(scale=2, restart_ms=3000, window_samples=[[0, 0, strip]],
                     display_samples=[[1, 1, strip]])
        with patch("statistics.correlation", return_value=.799350819), self.assertRaisesRegex(
                AssertionError, "correlation 0.799351, minimum 0.8"):
            window_restart(trace, [], source="display_samples")

    def test_input_clock_can_restart_after_last_wheel(self):
        row = dict(encoded=4667, schedule="repeat_idle", schedule_elapsed_ns=908_000_000, schedule_has_input=True)
        trace = dict(self.trace, restart_ms=3000, end=4900, drawables=[row])
        tail, = wheel_schedule(trace)["final_step"]
        self.assertEqual(tail, dict(reason="repeat_idle", encoded_after_wheel_ms=2267, input_age_ms=908,
                                    final_idle=True))
        earlier = dict(row, encoded=2405, schedule="short_animation", schedule_elapsed_ns=5_000_000)
        summary = wheel_schedule(dict(trace, drawables=[earlier, row]))
        self.assertEqual(summary["branches"], {"short_animation": 1, "repeat_idle": 1})
        self.assertFalse(summary["final_step"][0]["final_idle"])
        for change in (dict(schedule="unknown"), dict(schedule_elapsed_ns=True), dict(schedule_has_input=False)):
            with self.assertRaises(AssertionError):
                wheel_schedule(dict(trace, drawables=[dict(row, **change)]))

    def test_stale_repeat_after_newer_scene_fails_even_if_first_presentations_match(self):
        self.rows.reverse()
        check_budget([self.report()])
        self.rows.append(dict(self.rows[-1], presented=2500))
        with self.assertRaisesRegex(AssertionError, "Stale scene 1 "):
            self.report()
        self.rows[-1] = dict(self.rows[2], presented=2500)
        with self.assertRaisesRegex(AssertionError, "Stale scene 142 "):
            self.report()

    def test_repeat_cannot_tie_a_different_scene_even_during_warmup(self):
        self.rows.append(dict(self.rows[0], presented=self.rows[1]["presented"]))
        with self.assertRaisesRegex(AssertionError, "Distinct scenes"):
            self.report()

    def test_clock_validation_includes_skips_repeats_and_warmup(self):
        self.add_render_trace()
        self.rows.reverse()
        check_budget([self.report()])
        row = self.rows[-1]
        for change in (dict(gpu_start=None), dict(gpu_start=row["encoded"]-1),
                       dict(gpu_end=float("nan")), dict(gpu_ms=1),
                       dict(presented=row["gpu_start"]), dict(presented=None),
                       dict(presented=0, gpu_start=3900, gpu_end=3902)):
            self.rows.append(dict(row, **change))
            with self.subTest(change=change), self.assertRaises(AssertionError):
                self.report()
            self.rows.pop()
        for row in self.rows:
            del row["gpu_start"], row["gpu_end"]
        with self.assertRaisesRegex(AssertionError, "GPU clock"):
            self.report()

    def test_missing_redraw_policy_is_not_a_legacy_recording(self):
        self.add_render_trace()
        for row in self.rows:
            del row["confirmed_redraws"]
        with self.assertRaisesRegex(AssertionError, "redraw policy"):
            check_pacing(self.trace, "standard", legacy=True)
        for row in self.rows:
            del row["drawable_wait_ms"]
        check_pacing(self.trace, "standard", legacy=True)
        check_budget([self.report()])

    def test_legacy_duration_must_fit_before_presentation(self):
        self.rows[-1]["presented"] = self.rows[-1]["encoded"]+1
        with self.assertRaisesRegex(AssertionError, "presentation time"):
            self.report()

    def test_rendered_work_must_match_the_labeled_scene(self):
        self.add_render_trace()
        self.case["mode"] = self.trace["case"]["mode"] = "independent"
        with self.assertRaisesRegex(AssertionError, "lens count"):
            self.report()
        for row in self.rows:
            row.update(lenses=8, copies=3)
        check_budget([self.report()])
        for key, value in (("lenses", None), ("copies", 0), ("copies", 9),
                           ("copied_pixels", 2), ("copied_pixels", 3*1920*1080+1)):
            previous = self.rows[0][key]
            self.rows[0][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(AssertionError):
                self.report()
            self.rows[0][key] = previous
        self.case["mode"] = self.trace["case"]["mode"] = "opaque"
        for row in self.rows:
            row.update(lenses=0, copies=0, copied_pixels=0)
        check_budget([self.report()])
        self.rows[0]["copied_pixels"] = 1
        with self.assertRaisesRegex(AssertionError, "pixel count"):
            self.report()

    def test_budget_cannot_hide_unseen_updates_or_idle_work(self):
        run = self.report()
        for change in (dict(over_budget=7), dict(presented=119),
                       dict(idle_submissions=1), dict(missing_callbacks=1)):
            with self.subTest(change=change), self.assertRaises(SystemExit):
                check_budget([run, dict(run, **change)])

    def test_refresh_boundary_uses_raw_samples_before_rounding(self):
        for hz, delay, passes in ((60, 16.6666, True), (120, 8.3334, False)):
            self.case["hz"] = self.trace["case"]["hz"] = hz
            self.trace["updates"] = [[i, i*1000/hz, True] for i in range(1, 145)]
            for row, (i, start, _) in zip(self.rows, self.trace["updates"]):
                row.update(encoded=start+1, presented=start+delay)
            run = self.report()
            if passes:
                check_budget([run])
            else:
                with self.assertRaisesRegex(SystemExit, "120 over budget"):
                    check_budget([run])
            check_budget([dict(run, over_budget=6)])

    def test_policy_deltas_require_the_same_display_and_scene(self):
        row = dict(self.report(), pacing="standard", drawable_wait_p95_ms=4)
        baseline = dict(conditions={"gpu":"A"}, runs=[row])
        after = dict(row, pacing="confirmed", drawable_wait_p95_ms=1, latency_p95_ms=13)
        current = dict(baseline, runs=[after])
        result, = compare_policies(baseline, current)["confirmed_minus_standard"]
        self.assertEqual((result["drawable_wait_p95_ms_delta"], result["latency_p95_ms_delta"]), (-3, -2))
        for change in (dict(conditions={"gpu":"B"}), dict(runs=[dict(after, controls=24)])):
            with self.assertRaises(ValueError):
                compare_policies(baseline, dict(current, **change))

    def test_redraw_policy_matches_all_submissions(self):
        check_pacing(self.trace, "standard", legacy=True)
        with self.assertRaises(AssertionError):
            check_pacing(self.trace, "confirmed", legacy=True)
        for row in self.rows:
            row.update(confirmed_redraws=True, drawable_wait_ms=.1, limit=3, synchronized=True)
        check_pacing(self.trace, "confirmed")
        self.rows[-1]["drawable_wait_ms"] = 2
        with self.assertRaisesRegex(AssertionError, "Drawable wait"):
            check_pacing(self.trace, "confirmed")
        self.rows[-1]["drawable_wait_ms"] = .1
        self.rows[-1]["confirmed_redraws"] = False
        with self.assertRaises(AssertionError):
            check_pacing(self.trace, "confirmed")

    def test_skip_missing_callback_and_no_submission_are_distinct(self):
        self.rows[29]["presented"] = 0
        del self.rows[30]["presented"]
        del self.rows[31]
        r = self.report()
        self.assertEqual((r["skipped"], r["missing_callbacks"], r["unsubmitted"]), (1, 1, 1))
        self.assertEqual((r["estimated_missed_slots"], r["presented"]), (3, 117))

    def test_resize_checks_every_submission_and_preserves_launch_order(self):
        runs = list(sequence())
        self.assertEqual(len({name for name, *_ in runs}), 16)
        self.assertEqual([row[2:] for row in runs[:8]], [row[2:] for row in reversed(runs[8:])])
        self.trace["case"].update(width=1918, mode="independent", count=24)
        self.add_render_trace()
        for row in self.rows:
            row.update(width=1918, height=1078, lenses=24, copies=8, copied_pixels=1918 * 1078 * 8)
        self.assertEqual(measure(self.trace, 1918, 60, "after")["copies"], 8)
        with self.assertRaises(AssertionError):
            measure(self.trace, 1918, 60, "before")
        self.rows.append(dict(self.rows[-1], encoded=3100, presented=3110, gpu_start=3101, gpu_end=3103,
                              copied_pixels=1918 * 1078 * 7))
        with self.assertRaisesRegex(AssertionError, "Backdrop work changed"):
            measure(self.trace, 1918, 60, "after")

    def test_bad_identity_or_size(self):
        for mutation in (dict(width=1919), dict(height=1082), dict(x=-51), dict(encoded=1),
                         dict(completed=False), dict(presented=0)):
            with self.subTest(mutation=mutation), self.assertRaises(AssertionError):
                old = self.rows[-1]
                self.rows[-1] = dict(old, **mutation)
                self.report()
            self.rows[-1] = old

    def test_lost_focus_and_short_idle(self):
        self.trace["updates"][28][2] = False
        with self.assertRaises(AssertionError):
            self.report()
        self.trace["updates"][28][2] = True
        self.trace["end"] -= 750
        with self.assertRaises(AssertionError):
            self.report()
