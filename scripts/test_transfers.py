"""Verify matched offsets and prevent quiet changes to the Metal workload."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from blit_study import measure, sequence, verify
from transfer_report import ALIGNED, MARGINS, MIXED, circle_summary, summary


class Transfers(unittest.TestCase):
    def setUp(self):
        self.rows = []
        for width in (1920, 1918, 3840, 3838):
            for layout in ("independent", "shared"):
                height = width*9//16
                passes = 8 if layout == "independent" else 3
                old = width*height*passes
                samples = [dict(first=mode, offset_px=offset, untrimmed=1., planned=.5)
                           for offset in range(0, 24, 2) for mode in ("untrimmed", "planned")]
                self.rows.append(dict(width=width, height=height, layout=layout, passes=passes,
                                      copied_pixels=dict(planned=old if width == 3840 else 64, untrimmed=old),
                                      max_rgb_error=0, gpu_ms=samples))
        self.margins = {name: dict(size=[310, 510], passes=1, untrimmed_pixels=123000,
                                   lenses=2 if name.startswith("shared-") or name in MIXED else 1,
                                   copied_pixels=8096, visible_pixels=3000, max_error=0) for name in MARGINS | MIXED}
        self.margins["layers"].update(passes=3, lenses=3)
        for name in ("phase-832x640", "pitch-255", "clear-base", "transposed"):
            self.margins[name]["copied_pixels"] = 123000

    def test_clock_order_and_offset(self):
        r = summary(self.rows, self.margins)
        self.assertEqual(r["measured_pairs"], 192)
        self.assertEqual(r["runs"][0]["faster_pairs"], 24)
        for change in (dict(first="untrimmed"), dict(offset_px=0),
                       dict(planned=float("nan")), dict(untrimmed=0)):
            samples = self.rows[-1]["gpu_ms"]
            old = samples[-1]
            samples[-1] = dict(old, **change)
            with self.subTest(change=change), self.assertRaises(AssertionError):
                summary(self.rows, self.margins)
            samples[-1] = old

    def test_unexpected_pixel_difference_and_changed_control(self):
        original = self.margins["top-left"]
        for change in (dict(copied_pixels=123000), dict(max_error=1), dict(visible_pixels=0),
                       dict(passes=2), dict(lenses=3)):
            self.margins["top-left"] = dict(original, **change)
            with self.subTest(change=change), self.assertRaises(AssertionError):
                summary(self.rows, self.margins)
        self.margins["top-left"] = original
        self.rows[4]["copied_pixels"]["planned"] -= 1
        with self.assertRaisesRegex(AssertionError, "aligned"):
            summary(self.rows, self.margins)

    def test_aligned_matrix_checks_new_cases_without_weakening_earlier_recordings(self):
        for name in ALIGNED:
            self.margins[name] = self.margins["top-left"].copy()
        for name in ("phase-832x640", "pitch-255", "clear-base"):
            self.margins[name]["copied_pixels"] = 7000
        with self.assertRaisesRegex(AssertionError, "aligned"):
            summary(self.rows, self.margins)
        for row in self.rows:
            row["copied_pixels"]["planned"] = 64
        report = summary(self.rows, self.margins)
        self.assertEqual(report["margin_checks"], len(MARGINS | MIXED | ALIGNED))
        del self.margins["aligned-3-1"]
        with self.assertRaisesRegex(AssertionError, "margin matrix"):
            summary(self.rows, self.margins)

    def test_circle_orders_full_frame_and_transfer_digest(self):
        row = dict(max_rgb_error=0, pixels=1024, lenses=24, passes=1)
        records = {f"shift-{n}": row.copy() for n in range(28)}
        for size in ("960x540", "1920x1080", "1920x1088", "1918x1078", "3840x2160"):
            case = dict(row, passes=8 if size in ("960x540", "1918x1078") else 1)
            records[f"{size}-grid"] = dict(case, full_max_error=1, full_mean_error=.002)
            records[f"{size}-reverse"] = case
            records[f"{size}-continuous"] = dict(row, passes=8)
        initial = circle_summary(records)
        records["shift-0"]["pixels"] += 1
        self.assertNotEqual(initial, circle_summary(records))
        for key, update in (("shift-1", dict(max_rgb_error=1)),
                            ("1920x1080-reverse", dict(pixels=900)),
                            ("3840x2160-grid", dict(full_max_error=5)),
                            ("1918x1078-grid", dict(full_mean_error=.1))):
            with self.subTest(key=key), patch.dict(records[key], update), self.assertRaises(AssertionError):
                circle_summary(records)
        del records["shift-0"]
        with self.assertRaisesRegex(AssertionError, "circle matrix"):
            circle_summary(records)

    def test_travel_direction_and_fractional_scale(self):
        folder = Path(__file__).resolve().parents[1] / "evidence/performance/metal/travel/offscreen"
        records = json.loads((folder / "circles.json").read_text())
        saved = json.loads((folder / "results.json").read_text())
        report = circle_summary(records)
        self.assertEqual(report["circle_checks"], 156)
        self.assertEqual(report["circles_sha256"], saved["circles_sha256"])
        for key, update in (("960x540-move-2", dict(passes=8)),
                            ("1920x1080-return-4", dict(passes=1)),
                            ("1440x810-grid", dict(passes=12)),
                            ("2880x1620-grid", dict(full_max_error=5)),
                            ("3840x2160-return-1", dict(max_rgb_error=1))):
            with self.subTest(key=key), patch.dict(records[key], update), self.assertRaises(AssertionError):
                circle_summary(records)
        records["replacement"] = records.pop("1440x810-return-3")
        with self.assertRaisesRegex(AssertionError, "1440x810-return-3"):
            circle_summary(records)

    def test_substituted_case_or_submedian_change_is_detectable(self):
        digest = summary(self.rows, self.margins)["samples_sha256"]
        self.margins["top-left"]["copied_pixels"] += 1
        self.assertNotEqual(digest, summary(self.rows, self.margins)["samples_sha256"])
        self.margins["alternate"] = self.margins.pop("shared-1x")
        with self.assertRaisesRegex(AssertionError, "margin matrix"):
            summary(self.rows, self.margins)

    def test_live_orders_and_aligned_control(self):
        cases = list(sequence())
        self.assertEqual(len({r[0] for r in cases}), 64)
        self.assertEqual([r[2:] for r in cases[:32]], [r[2:] for r in reversed(cases[32:])])
        costs = {(r["width"], r["layout"]): r for r in self.rows}
        runs = []
        for _, _, width, layout, _, build in cases:
            item = costs[width, layout]
            key = "planned" if build == "after" else "untrimmed"
            runs.append(dict(width=width, height=item["height"], copies=item["passes"],
                             build=build, pixels_per_draw=item["copied_pixels"][key]))
        with patch("blit_study.verify_runs", return_value=dict(runs=runs)):
            self.assertEqual(verify(None)["runs"], runs)
            runs[16]["pixels_per_draw"] -= 1
            with self.assertRaisesRegex(AssertionError, "Aligned"):
                verify(None)

    def test_changing_copy_count_fails(self):
        draw = dict(lenses=24, copies=8, copied_pixels=8192)
        trace = {"drawables": [draw, dict(draw)]}
        with (patch("blit_study.check_pacing"), patch("blit_study.grade", return_value={"presented": 119}),
              patch("blit_study.presentation_stages", return_value={"gpu": {}}) as stages):
            result = measure(trace, 1920, "independent", 60)
            self.assertEqual(result["pixels_per_draw"], 8192)
            self.assertEqual(result["stages"], {"gpu": {}})
            stages.assert_called_once_with(trace, 3, 119)
            trace["drawables"][1]["copies"] = 7
            with self.assertRaisesRegex(AssertionError, "workload"):
                measure(trace, 1920, "independent", 60)
