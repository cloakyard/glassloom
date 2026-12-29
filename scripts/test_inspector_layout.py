"""Exercise the desktop inspector grader with independent corruptions."""
import json
import runpy
import unittest
from pathlib import Path

REPLAY = runpy.run_path(str(Path(__file__).with_name("verify-inspector-layout.py")))
ARCHIVE = REPLAY["ARCHIVE"]


class InspectorLayout(unittest.TestCase):
    def setUp(self):
        self.folder = ARCHIVE / "windows"
        self.rows = json.loads((self.folder / "states.json").read_text())
        self.by_step = {row["step"]: row for row in self.rows}

    def reject(self, reason):
        with self.assertRaisesRegex(ValueError, reason):
            REPLAY["grade"](self.folder, "windows", self.rows, [520, 0, 200, 400])

    def test_original_focus_failures(self):
        for name, platform in (("mac", "mac"), ("debian", "ubuntu")):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "focus"):
                row = json.loads((ARCHIVE / f"{name}-before.json").read_text())
                REPLAY["check_peers"](row, platform, "Glass strength", 164, 325, False)

    def test_skipping_cancel(self):
        self.rows.remove(self.by_step["cancel"])
        self.reject("sequence")

    def test_canceled_preview_persisted(self):
        self.by_step["late"]["status"]["saved"] = 1
        self.reject("saved")

    def test_clamped_value_overwrites_preference(self):
        self.by_step["limited"]["status"]["preferred"] = 199
        self.reject("preferred")

    def test_live_ancestor_changed_by_locked_press(self):
        self.by_step["stationary"]["status"]["sample"] += 1
        self.reject("sample")

    def test_unavailable_divider_advertised(self):
        node, = [n for n in self.by_step["locked"]["peers"] if n["name"] == "Resize inspector"]
        node["enabled"] = True
        self.reject("availability")

    def test_compact_retains_hidden_peers(self):
        self.by_step["compact"]["peers"].append(self.by_step["start"]["peers"][0])
        self.reject("mounted controls")

    def test_stale_lift_overwrites_binding(self):
        self.by_step["ignored"]["status"]["preferred"] = 210
        self.reject("preferred")

    def test_stale_image_with_current_peers(self):
        self.by_step["stretch"]["image"] = "open.png"
        self.reject("swatch edges")

    def test_missing_linux_announcements(self):
        rows = json.loads((ARCHIVE / "ubuntu/states.json").read_text())
        row, = [r for r in rows if r["step"] == "commit"]
        row["peers"] = [n for n in row["peers"] if n["bounds"]]
        with self.assertRaisesRegex(ValueError, "mounted controls"):
            REPLAY["check_peers"](row, "ubuntu", "Resize inspector", 240, 720, False)


if __name__ == "__main__":
    unittest.main()
