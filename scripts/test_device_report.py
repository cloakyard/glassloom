import json
from pathlib import Path
import unittest

from device_report import check_report


class Replay(unittest.TestCase):
    def setUp(self):
        folder = Path(__file__).resolve().parents[1] / "evidence/interaction/refresh"
        self.phone = json.loads((folder / "iPhone.json").read_text())
        self.tablet = json.loads((folder / "iPad.json").read_text())
        self.software = json.loads((folder / "chromium-software.json").read_text())

    def test_complete_replay_preserves_renderer_evidence(self):
        summary = check_report(self.software)
        for name in ("WebGPU", "WebGL 2"):
            self.assertEqual(summary[name]["cases"], 6)
        self.assertIs(summary["WebGPU"]["isFallbackAdapter"], True)
        self.assertIn("SwiftShader", summary["WebGL 2"]["renderer"])
        del self.software["WebGPU"]["adapter"]
        self.assertIsNone(check_report(self.software)["WebGPU"]["isFallbackAdapter"])
        self.software["WebGPU"]["adapter"] = {"isFallbackAdapter": False}
        self.assertIs(check_report(self.software)["WebGPU"]["isFallbackAdapter"], False)
        self.software["WebGPU"]["adapter"]["isFallbackAdapter"] = "false"
        with self.assertRaisesRegex(ValueError, "fallback flag"):
            check_report(self.software)

    def test_unsupported_adapter_never_counts_as_webgpu(self):
        for report in (self.phone, self.tablet):
            with self.assertRaisesRegex(ValueError, "WebGPU"):
                check_report(report)
            summary = check_report(report, simulator=True)
            self.assertIn("untested", summary["WebGPU"])
            self.assertEqual(summary["WebGL 2"]["cases"], 6)
        self.tablet["WebGPU"]["error"] = "device lost"
        with self.assertRaisesRegex(ValueError, "device lost"):
            check_report(self.tablet, simulator=True)

    def test_recovery_input_and_timing_are_required(self):
        for field, value in [("resume", False), ("idleDraws", 1), ("loss", "Unavailable"),
                             ("readbackMs", [1] * 29), ("readbackMs", [float("nan")] * 30)]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                check_report({**self.phone, "WebGL 2": {**self.phone["WebGL 2"], field: value}}, simulator=True)
        self.phone["opaque"]["inputChanged"] = False
        with self.assertRaisesRegex(ValueError, "opaque"):
            check_report(self.phone, simulator=True)

    def test_matching_package_required_when_requested(self):
        with self.assertRaisesRegex(ValueError, "does not match"):
            check_report(self.phone, simulator=True, package=Path(__file__).parent)

    def test_size_and_reversal_are_checked(self):
        step = self.phone["WebGL 2"]["cases"][2]
        for field, value in [("width", 1), ("ratio", 1.5), ("changed", 99), ("changed", 999999)]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                original = step[field]
                step[field] = value
                check_report(self.phone, simulator=True)
            step[field] = original
