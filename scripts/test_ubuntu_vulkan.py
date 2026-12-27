"""Check lifecycle receipts without a Vulkan device."""
import json
from pathlib import Path
import runpy
import tempfile
import unittest


check = runpy.run_path(str(Path(__file__).with_name("check-ubuntu-vulkan.py")))["check"]


class VulkanLifecycleTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.data = dict(adapter="Test adapter",
                         snapshot=dict(extent=[3840, 2160], base_bytes=34000000, full_bytes=46000000),
                         lifecycle=dict(cycles=100, matching_frames=800, levels=[1, 2, 3, 4, 5, 5, 1, 1],
                                        idle_allocations=2, idle_bytes=512000))
        self.output = self.root / "sw-life.json"
        self.status = self.root / "sw-life-status.txt"
        self.output.write_text(json.dumps(self.data))
        self.status.write_text("0\n")

    def test_separate_aborted_probe_never_increases_frame_count(self):
        (self.root / "lifecycle.json").write_text(json.dumps(dict(self.data, adapter="First")))
        log = self.root / "lifecycle.log"
        log.write_text("Aborted (core dumped)\n")
        result = check(self.root, discarded=True)
        self.assertEqual(result["discarded"], {"adapter": "First", "reason": "aborted"})
        self.assertEqual(result["lifecycle"]["matching_frames"], 800)
        log.write_text("")
        with self.assertRaisesRegex(ValueError, "lacks"):
            check(self.root, discarded=True)

    def test_complete_output_still_requires_a_clean_exit(self):
        self.status.unlink()
        with self.assertRaises(FileNotFoundError):
            check(self.root)
        for status in ("134", "-6", "", "0\n134"):
            self.status.write_text(status)
            with self.subTest(status=status), self.assertRaisesRegex(ValueError, "exit 0"):
                check(self.root)
        self.status.write_text("0")
        (self.root / "sw-life.log").write_text("SIGABRT\n")
        with self.assertRaisesRegex(ValueError, "abort"):
            check(self.root)

    def test_reject_malformed_metrics(self):
        for group, field, value in (("snapshot", "extent", [2160, 3840]), ("snapshot", "base_bytes", 0),
                                    ("snapshot", "full_bytes", 10), ("lifecycle", "cycles", 100.0),
                                    ("lifecycle", "matching_frames", 799), ("lifecycle", "idle_bytes", -1),
                                    ("lifecycle", "idle_allocations", True),
                                    ("lifecycle", "levels", [1, 2, 3, 4, 5, 1, 1, 1])):
            data = {**self.data, group: {**self.data[group], field: value}}
            self.output.write_text(json.dumps(data))
            with self.subTest(field=field), self.assertRaises(ValueError):
                check(self.root)


if __name__ == "__main__":
    unittest.main()
