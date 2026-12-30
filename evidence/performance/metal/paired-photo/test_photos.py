"""Exercise independent restart observations on the same input."""
import json
from pathlib import Path
import runpy
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
study = runpy.run_path(HERE / "check.py")
from presentation_trace import report


def load(name):
    return json.loads((HERE / "live" / name).read_text())


class PairedPhotos(unittest.TestCase):
    def setUp(self):
        self.trace = load("reverse-chelsea-120.json")
        self.rows = self.trace["display_samples"]

    def test_first_observations_are_independent(self):
        details = report(self.trace, 73)
        first = details["display_restart"]
        self.assertEqual(details["window_restart"]["sample_step"], 73)
        self.assertEqual(first["sample_step"], 74)
        self.assertEqual(first["metal_step"], 76)
        self.assertLess(first["arrival_ms"], first["sample_ms"])
        self.assertIn(73, details["measured"]["missing"])

    def test_photo_metadata(self):
        with self.assertRaises(AssertionError):
            study["measure"](self.trace, "brick", 120, {})

    def test_foreign_display_strip(self):
        foreign = load("forward-astronaut-120.json")["display_samples"]
        for dest, src in zip(self.rows, foreign):
            dest[2] = src[2]
        with self.assertRaisesRegex(AssertionError, "Mismatched photograph"):
            report(self.trace)

    def test_window_used_twice(self):
        self.trace["display_samples"] = self.trace["window_samples"]
        with self.assertRaisesRegex(AssertionError, "Duplicated"):
            report(self.trace)

    def test_lost_hold(self):
        del self.rows[:9]
        with self.assertRaisesRegex(AssertionError, "history"):
            report(self.trace)

    def test_duplicate_display_sample(self):
        self.rows.insert(2, self.rows[1])
        with self.assertRaisesRegex(AssertionError, "order"):
            report(self.trace)

    def test_reversed_arrival(self):
        self.rows[2][1] = self.rows[1][1] - 1
        with self.assertRaisesRegex(AssertionError, "order"):
            report(self.trace)

    def test_change_delivered_before_input(self):
        start = self.trace["wheel_queued"][72][1]
        next(row for row in self.rows if row[0] > start)[1] = start - 1
        with self.assertRaisesRegex(AssertionError, "before the matching input"):
            report(self.trace)

    def test_wrong_pause(self):
        self.trace["restart_ms"] = 500
        with self.assertRaises(AssertionError):
            study["measure"](self.trace, "chelsea", 120, {})

    def test_focus_loss(self):
        self.trace["key"] = False
        with self.assertRaises(AssertionError):
            report(self.trace)

    def test_sampling_must_be_opted_in(self):
        for flags in (dict(display_stream=True), dict(photo="coffee"),
                      dict(window_stream=True, photo="../file"), dict(window_stream=True)):
            with self.subTest(flags=flags), self.assertRaises(ValueError):
                study["capture_case"](None, None, 1920, 24, "travel-shared", 120, **flags)

    def test_capture_options_must_match_both_streams(self):
        def save(args, *, env, **_):
            self.assertEqual(env["GLASS_FRAME_WINDOW"], "paired")
            self.assertEqual(env["GLASS_FRAME_PHOTO"], "chelsea")
            Path(args[2]).write_text(json.dumps(self.trace))

        with TemporaryDirectory() as tmp, patch("frame_study.subprocess.run", side_effect=save):
            path = Path(tmp) / "trace.json"
            def capture():
                study["capture_case"](path, Path("probe"), 1920, 24, "travel-shared", 120,
                                      wheel=True, layer="ordered", restart_ms=3000,
                                      window_stream=True, display_stream=True, photo="chelsea")
            capture()
            self.assertEqual(json.loads(path.read_text()), self.trace)
            self.trace["photo"] = "brick"
            with self.assertRaisesRegex(ValueError, "requested photo"):
                capture()
            self.trace["display_samples"] = []
            with self.assertRaisesRegex(ValueError, "filtered display"):
                capture()

    def test_explicit_interruption_is_required(self):
        with self.assertRaisesRegex(AssertionError, "Incomplete study"):
            study["verify"](HERE / "live")
        with self.assertRaises(AssertionError):
            study["verify"](HERE / "live", interrupted_at="reverse-coffee-60.json")

    def test_resume_rechecks_the_probe_and_prefix(self):
        with self.assertRaisesRegex(ValueError, "identical release probe"):
            study["resume_prefix"](HERE / "live", "0"*64)
        receipts = load("captures.json")
        self.assertEqual(study["resume_prefix"](HERE / "live", receipts[0]["probe_sha256"]), receipts)

    def test_idle_draw_is_not_hidden(self):
        trace = load("reverse-brick-60.json")
        self.assertEqual(study["measure"](trace, "brick", 60, {})["idle"], 1)

    def test_never_infer_a_display_from_the_window(self):
        del self.trace["display_samples"]
        self.assertNotIn("display_restart", report(self.trace))


if __name__ == "__main__":
    unittest.main()
