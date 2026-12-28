"""Exercise the launch clock and ordered Metal grader without starting an app."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import check
from test_ordered_wheel import ordered


class LaunchSpacing(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "live"
        self.now = 0
        self.launches = 0

    def probe(self, command, *, env, check, timeout):
        self.assertEqual(command[1], "--frame-study")
        self.assertEqual(command[3:], ["1920", "24", "independent", "120"])
        self.assertEqual([env["GLASS_FRAME_" + key] for key in ("DRAWABLES", "WHEEL", "LAYER", "LINK")],
                         ["3", "1", "ordered", "0"])
        trace = ordered()
        del trace["case"]
        rows = trace["drawables"]
        if self.launches in (0, 1, 2):
            # The untimed prime and the first immediate launch lose step 1.
            # The delayed launch recovers it on a second submission.
            if self.launches == 2:
                rows.insert(1, dict(rows[0], encoded=rows[0]["encoded"] + .5))
            rows[0]["presented"] = 0
        if self.launches == 3:
            rows[24]["presented"] = 0
        self.launches += 1
        self.now += 4_500_000_000
        command[2].write_text(json.dumps(trace))

    def pause(self, seconds):
        self.now += round(seconds * 1e9) + 700_000

    def overhead(self, path):
        self.now += 2_000_000

    def record(self):
        with patch.object(check, "monotonic_ns", lambda: self.now), \
                patch.object(check, "sleep", self.pause), \
                patch.object(check, "check_focus", self.overhead), \
                patch.object(check.subprocess, "run", self.probe), patch("builtins.print"):
            check.capture(self.root, Path(__file__))

    def test_balanced_schedule_excludes_prime_and_counts_visible_positions(self):
        self.record()
        report = check.verify(self.root)
        self.assertEqual(self.launches, 17)
        self.assertIsNone(report["prime"]["elapsed_gap_ms"])
        self.assertEqual(report["prime"]["first_visible_step"], 2)
        self.assertEqual([r["elapsed_gap_ms"] for r in report["runs"]],
                         [2, 1500.7, 1500.7, 2, 1500.7, 2, 2, 1500.7] * 2)
        immediate, delayed = report["groups"]
        self.assertEqual((immediate["first_shown"], delayed["first_shown"]), (7, 8))
        self.assertEqual((immediate["missing_warmups"], delayed["missing_warmups"]), (1, 0))
        self.assertEqual((immediate["complete_measured"], delayed["complete_measured"]), (8, 7))
        self.assertEqual(report["runs"][1]["warmup_skipped_drawables"], 1)

    def test_bad_clock_or_receipts_cannot_be_regraded(self):
        self.record()
        path = self.root / "captures.json"
        original = path.read_text()
        for index, field, value in [(1, "start_ns", 0), (1, "start_ns", 6_000_000_000),
                                    (2, "start_ns", 10_000_000_000), (3, "end_ns", True),
                                    (4, "requested_ms", 1500), (8, "probe_sha256", "0" * 64),
                                    (9, "name", "00-prime.json")]:
            with self.subTest(index=index, field=field), self.assertRaises(AssertionError):
                data = json.loads(original)
                data[index][field] = value
                check.save(path, data)
                check.verify(self.root)
        path.write_text(original)
        (self.root / "00-prime.json").write_text("{}")
        with self.assertRaisesRegex(AssertionError, "Changed trace"):
            check.verify(self.root)

    def test_stop_after_interruption(self):
        def interrupted(command, **kwargs):
            command[2].write_text('{"interrupted":true}')

        with patch.object(check.subprocess, "run", side_effect=interrupted) as probe, \
                patch("builtins.print"), self.assertRaises(InterruptedError):
            check.capture(self.root, Path(__file__))
        probe.assert_called_once()
        self.assertFalse((self.root / "captures.json").exists())


if __name__ == "__main__":
    unittest.main()
