"""Regression checks for joining paints, commits and Wayland presentation feedback."""
import json
from pathlib import Path
import runpy
import shutil
import tempfile
import unittest

scripts = Path(__file__).resolve().parent
probe = runpy.run_path(str(scripts/"verify-slider-presentation.py"))
archive = scripts.parent/"evidence/interaction/slider/presentation"
feedback = probe["feedback"]


class PresentationTests(unittest.TestCase):
    def setUp(self):
        self.lines = [
            "glass-presentation clock 1",
            "slider-trace 10 paint 1 20",
            "glass-presentation request 1 1 12",
            "glass-presentation returned 1 18 true",
            "glass-presentation request 2 1 20",
            "glass-presentation returned 2 36 true",
            "glass-presentation discarded 1 37",
            "glass-presentation shown 2 45 33 16666667 120 1",
        ]

    def test_same_paint_can_have_two_commits(self):
        paints, (first, redraw) = feedback(self.lines)
        self.assertEqual(paints, {1: (10, 20.)})
        self.assertEqual(first.tag, redraw.tag)
        self.assertIsNone(first.shown)
        self.assertEqual((redraw.shown, redraw.receipt), (33, 45))
        self.assertLess(redraw.shown, redraw.returned)

    def test_clock_must_match_linux_input_timestamps(self):
        for clock in ([], ["glass-presentation clock 0"], self.lines[:1] * 2):
            with self.assertRaisesRegex(AssertionError, "CLOCK_MONOTONIC"):
                feedback(clock + self.lines[1:])

    def test_requires_one_terminal_event_per_request(self):
        with self.assertRaisesRegex(AssertionError, "missing feedback"):
            feedback(self.lines[:-1])
        with self.assertRaisesRegex(AssertionError, "unexpected feedback"):
            feedback(self.lines + [self.lines[-1]])
        with self.assertRaisesRegex(AssertionError, "unknown request"):
            feedback(self.lines + ["glass-presentation discarded 3 50"])

    def test_reject_wrong_tag_failed_draw_or_impossible_timestamp(self):
        for i, text, expected in (
            (2, "request 1 2 12", "wrong paint"),
            (3, "returned 1 14 false", "failed"),
            (4, "request 1 1 20", "duplicate request"),
            (7, "shown 2 45 19 0 0 0", "presentation time"),
            (7, "shown 2 45 46 0 0 0", "presentation time"),
            (7, "shown 2 35 33 0 0 0", "receipt precedes"),
        ):
            invalid = self.lines.copy()
            invalid[i] = "glass-presentation " + text
            with self.assertRaisesRegex(AssertionError, expected):
                feedback(invalid)

    def test_interval_bounds_include_capture_time_rounding(self):
        classify = probe["timing"]
        interval = [32., 40.]
        self.assertEqual(classify(31_994_999, interval), "before")
        self.assertEqual(classify(31_995_000, interval), "during")
        self.assertEqual(classify(40_005_000, interval), "during")
        self.assertEqual(classify(40_005_001, interval), "after")

    def test_report_embeds_the_archive_as_inert_data(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/"report.html"
            key = "painted/light/wayland"
            result = {"runs": {key: {"adapter": "</script>"}}}
            probe["write_report"](archive, result, path)
            payload = path.read_text().split('id="trace">', 1)[1].split('</script>', 1)[0]
            decoded = json.loads(payload)
            self.assertEqual(decoded["runs"], result["runs"])
            self.assertTrue(decoded["atlases"][key].startswith("UklGR"))

    def test_archived_miss_precedes_the_target_presentation(self):
        folder = archive/"painted/light/wayland"
        with probe["dispatch"]["windows"](folder) as windows:
            report = probe["grade"](windows, "light", "painted")
            with tempfile.TemporaryDirectory() as temp:
                fixture = Path(temp)/"fixture"
                shutil.copytree(windows, fixture)
                trace = fixture/"motion.json"
                data = json.loads(trace.read_text())
                data["schedule"] = "presented"
                trace.write_text(json.dumps(data))
                with self.assertRaisesRegex(AssertionError, "early readback"):
                    probe["grade"](fixture, "light", "presented")
        drag = report["drags"][6]
        self.assertLess(drag["paint_ms"], drag["shots"][0]["interval_ms"][0])
        self.assertEqual(drag["shown_vs_first_capture"], "after")
        self.assertLess(drag["shots"][0]["tag"], drag["shown_tag"])
        self.assertEqual(drag["shots"][1]["result"], "at target")
