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
