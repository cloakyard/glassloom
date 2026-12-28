"""Reject a wrong lens, a transient match, and a mislabeled renderer in the timing study."""
import json
from pathlib import Path
import runpy
import tempfile
import unittest

import numpy as np
from PIL import Image

study = runpy.run_path(str(Path(__file__).with_name("verify-clear-timing.py")))


class ClearTimingTests(unittest.TestCase):
    def test_overlap_includes_waiting_for_the_surface(self):
        logs = ("chart-input 1 10\nchart-input 0 50\n"
                "preparation acquire_us=60..390\npreparation submit_us=400..410\n"
                "preparation present_us=415..416\npreparation probe_us=55..395\n")
        spans = study["submission_timing"]
        self.assertEqual(spans(logs)["overlap_ms"], .335)
        self.assertEqual(spans(logs.replace("55..395", "416..756"))["overlap_ms"], 0)
        with self.assertRaises(AssertionError):
            spans(logs.replace("60..390", "390..60"))
        with self.assertRaises(ValueError):
            spans(logs.replace("present_us", "missing"))
        with self.assertRaises(AssertionError):
            spans(logs + "preparation yield_us=55..75\n")
        with self.assertRaisesRegex(AssertionError, "after private submission"):
            spans(logs.replace("0 50", "0 65"))
        with self.assertRaisesRegex(AssertionError, "invalid live frame order"):
            spans(logs + logs[logs.index("preparation acquire"):logs.index("preparation probe")])

    def test_input_during_private_submission_is_not_an_early_pair(self):
        path = study["ROOT"]/"evidence/performance/reveal/priority/in-flight"
        with self.assertRaisesRegex(AssertionError, "after private submission"):
            study["submission_timing"]((path/"window.log").read_text())
        with self.assertRaisesRegex(AssertionError, "both inputs must precede"):
            study["grade"](path, "light", "wayland-1", interrupt="dismiss")

    def test_early_and_settled_runs_are_not_interchangeable(self):
        early = study["ROOT"]/"evidence/performance/reveal/early"
        for mode in ("before", "after", "dismiss"):
            path = early/mode/"dark/wayland-1"
            result = study["grade"](path, "dark", "wayland-1", interrupt=mode)
            self.assertEqual(result["events"][1]["state"], "bare" if mode == "dismiss" else "quarter")
            with self.assertRaises(AssertionError):
                study["grade"](path, "dark", "wayland-1", prepared=True)
        with self.assertRaises(AssertionError):
            study["grade"](early/"before/light/x11-2", "light", "x11-2", interrupt="after")

    def test_reveal_requires_consistent_faces_and_forward_progress(self):
        bare = np.zeros((12, 4, 3), dtype=np.int16)
        bare[:, 2:] = 255
        clear = np.where(bare, 255, 32)
        quarter = np.where(bare, 214, 32)
        mixed = clear.copy()
        mixed[6:] = quarter[6:]
        def grade(frames, dismiss=False):
            study["check_tints"](np.stack(frames), bare, [(0, 6), (6, 12)], 1, "dark", dismiss)
        grade([clear, quarter])
        for frames in ([quarter, clear], [mixed], [bare]):
            with self.assertRaises(AssertionError):
                grade(frames)
        with self.assertRaises(AssertionError):
            grade([quarter], True)

    def test_first_draw_must_use_the_reported_preparation_path(self):
        worker = "glass-worker launch_us=50\nglass-prepared 16x16 submit_us=452000\n"
        event = "chart-input 1 10\n"
        ready = "glass-ready true\n"
        logs = worker + event + ready
        check = study["preparation"]
        self.assertEqual(check(logs, True), {"worker_submit_ms": 452.0})
        self.assertEqual(check(event, False), {})
        with self.assertRaises(AssertionError):
            check(logs, False)
        for invalid in (event, worker + logs, event + worker + ready, logs.replace("true", "false")):
            with self.subTest(invalid=invalid), self.assertRaises(AssertionError):
                check(invalid, True)

    def test_transient_match_does_not_end_the_interval(self):
        times = np.array([[3, 8], [12, 16], [18, 24], [27, 32], [40, 44]])
        result = study["stable_interval"](times, np.arange(5), np.array([False, True, False, True, True]), 2)
        self.assertEqual(result, [16, 30])

    def test_last_frame_must_match(self):
        with self.assertRaisesRegex(AssertionError, "never reached"):
            study["stable_interval"](np.array([[1, 3], [4, 9]]), np.arange(2), np.array([True, False]), 0)

    def test_silent_fallback_is_detected(self):
        path = study["ARCHIVE"]/"first/ordinary/light/x11-1"
        with self.assertRaises(AssertionError):
            study["grade"](path, "light", "x11-1", general=True)

    def test_one_stale_capsule_fails(self):
        source = study["ARCHIVE"]/"first/ordinary/light/x11-1"
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            for name in ("timing.json", "window.log", "vulkan.txt"):
                (path/name).symlink_to(source/name)
            with Image.open(source/"strips.png") as image:
                pixels = np.array(image)
            info = json.loads((source/"timing.json").read_text())
            for i, (start, _) in enumerate(info["samples_ms"]):
                if start >= info["events"][-1]["handled_ms"]:
                    pixels[44:76, 4*i:4*(i+1)] = pixels[44:76, :4]
            Image.fromarray(pixels).save(path/"strips.png")
            with self.assertRaises(AssertionError):
                study["grade"](path, "light", "x11-1")

    def test_shifted_input_timestamp_fails(self):
        source = study["ARCHIVE"]/"first/ordinary/light/x11-1"
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            for name in ("timing.json", "vulkan.txt", "strips.png"):
                (path/name).symlink_to(source/name)
            lines = (source/"window.log").read_text().splitlines()
            i = next(i for i, line in enumerate(lines) if line.startswith("chart-input 2 "))
            lines[i] = "chart-input 2 " + str(int(lines[i].split()[-1]) + 2000)
            (path/"window.log").write_text("\n".join(lines)+"\n")
            with self.assertRaisesRegex(AssertionError, "input clock mismatch"):
                study["grade"](path, "light", "x11-1")
