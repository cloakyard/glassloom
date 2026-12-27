"""Use a synthetic clock to distinguish wheel dispatch, scene updates and repeated images."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from paired_frames import check_focus, check_receipts, probe_hashes, receipt
from wheel_pacing import capture_run, measure, sequence


class WheelPacing(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(x=-2*i, width=1920, height=1080, encoded=i*16+1,
                          confirmed_redraws=True, drawable_wait_ms=.5, limit=3, synchronized=True, transaction=False,
                          lenses=24, copies=8, copied_pixels=1658880, completed=True,
                          gpu_start=i*16+2, gpu_end=i*16+4, gpu_ms=2, presented=i*16+10)
                     for i in range(1, 145)]
        self.trace = dict(case=dict(width=1920, count=24, mode="independent", hz=60),
                          key=True, scale=2, max_hz=120, appearance="NSAppearanceNameAqua",
                          increase_contrast=False, reduce_transparency=False, end=4900,
                          wheel_queued=[[i, i*16-2] for i in range(1, 145)],
                          updates=[[i, i*16, True] for i in range(1, 145)],
                          drawables=self.rows)

    def report(self):
        return measure(self.trace, 1920, "independent", 60)

    def test_orders(self):
        runs = list(sequence())
        self.assertEqual(len(set(r[0] for r in runs)), 24)
        self.assertEqual([r[2:] for r in runs[:12]], [r[2:] for r in reversed(runs[12:])])

    def test_distinct_builds_in_capture_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            probes = {role: root / role for role in ("before", "after")}
            for path in probes.values():
                path.write_bytes(b"same")
            with self.assertRaisesRegex(ValueError, "identical"):
                probe_hashes(probes)
            probes["after"].write_bytes(b"candidate")
            hashes = probe_hashes(probes)
            receipts = []
            for name, *_, build in sequence():
                (root / name).write_text(name)
                receipts.append(receipt(root / name, hashes[build]))
            manifest = root / "captures.json"
            manifest.write_text(json.dumps(receipts))
            self.assertEqual(check_receipts(root, sequence), hashes)
            manifest.write_text(json.dumps(receipts[::-1]))
            with self.assertRaisesRegex(AssertionError, "launch order"):
                check_receipts(root, sequence)
            manifest.write_text(json.dumps(receipts))
            (root / receipts[-1]["name"]).write_text("replaced")
            with self.assertRaisesRegex(AssertionError, "Trace"):
                check_receipts(root, sequence)

    def test_gaps_before_and_after_encoding(self):
        self.rows[31]["presented"] += 8
        result = self.report()
        for stage in ("dispatch", "handler", "encode"):
            self.assertEqual(result[f"longest_{stage}_interval_ms"], 16)
        self.assertEqual(result["longest_interval_ms"], 24)
        del self.rows[31]
        result = self.report()
        self.assertEqual(result["unsubmitted"], 1)
        self.assertIsNone(result["longest_encode_interval_ms"])
        self.rows[31]["transaction"] = True
        with self.assertRaisesRegex(AssertionError, "Transaction"):
            self.report()

    def test_focus_loss_stops_new_windows_and_preserves_capture(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "trace.json"
            path.write_text(json.dumps(self.trace))
            check_focus(path)
            self.trace["updates"][42][2] = False
            path.write_text(json.dumps(self.trace))
            with self.assertRaises(InterruptedError):
                check_focus(path)
            self.assertEqual(json.loads(path.read_text()), self.trace)

    def test_repeats_and_skips_keep_the_first_display_time(self):
        self.rows[28]["presented"] = 0
        self.rows.insert(29, dict(self.rows[28], presented=29*16+11))
        self.rows.append(dict(self.rows[-1], encoded=2320, gpu_start=2321, gpu_end=2323, presented=2330))
        result = self.report()
        self.assertEqual((result["presented"], result["skipped"]), (120, 1))
        self.assertEqual((result["repeated"], result["endpoint_repeats"], result["repeated_gpu_ms"]), (2, 1, 4))
        self.assertEqual((result["queue_to_handler_p95_ms"], result["queue_to_screen_p95_ms"]), (2, 12))

    def test_lost_reordered_and_overlapping_inputs_fail(self):
        for bad in ([42, 0], [43, 101], [42, 674], [42, float("nan")]):
            self.trace["wheel_queued"][41] = bad
            with self.subTest(bad=bad), self.assertRaises(AssertionError):
                self.report()
        del self.trace["wheel_queued"][41]
        with self.assertRaises(AssertionError):
            self.report()

    def test_last_second_begins_after_keep_alive(self):
        self.trace["end"] = 4000
        with self.assertRaisesRegex(AssertionError, "post-input idle"):
            self.report()

    def test_only_identified_interruptions_get_one_retry(self):
        with tempfile.TemporaryDirectory() as tmp, patch("frame_study.subprocess.run") as run:
            path = Path(tmp) / "trace.json"
            interrupted = {"interrupted": True}
            results = iter([interrupted, self.trace, interrupted, interrupted])
            run.side_effect = lambda *a, **kw: path.write_text(json.dumps(next(results)))
            with patch("builtins.print"):
                capture_run(path, "probe", 1920, "independent", 60)
                self.assertEqual(json.loads(path.read_text()), self.trace)
                with self.assertRaises(InterruptedError):
                    capture_run(path, "probe", 1920, "independent", 60)
            self.assertEqual(run.call_count, 4)
            run.side_effect = RuntimeError("encoding failed")
            with self.assertRaisesRegex(RuntimeError, "encoding failed"):
                capture_run(path, "probe", 1920, "independent", 60)
            self.assertEqual(run.call_count, 5)
