"""Regression tests for native scroll ownership and tap delivery."""
import json
from pathlib import Path
import runpy
import unittest

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "evidence/interaction/apple-27/handoff"
verify = runpy.run_path(str(HERE / "verify-touch-handoff.py"))


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.record = json.loads((DATA / "iPhone.json").read_text())["light"]

    def reject(self, message):
        with self.assertRaisesRegex(ValueError, message):
            verify["check"]("light", self.record)

    def test_both_devices_and_appearances(self):
        for family, platform in (("iPhone", "iOS"), ("iPad", "iPadOS")):
            data = json.loads((DATA / f"{family}.json").read_text())
            for mode in ("light", "dark"):
                record = data[mode]
                self.assertEqual(record["conditions"]["platform"], platform)
                self.assertTrue(record["conditions"]["os"].startswith("Version 27."))
                verify["check"](mode, record)
                verify["check_optics"](record)

    def test_offline_review_keeps_the_verified_frames_and_stamped_events(self):
        import base64
        review = runpy.run_path(str(HERE / "review-touch-handoff.py"))
        data = review["read"](DATA)
        for device, themes in data.items():
            expected = json.loads((DATA / f"{device}.json").read_text())
            for theme, record in themes.items():
                prefix, image = record.pop("sheet").split(",", 1)
                self.assertEqual(prefix, "data:image/png;base64")
                self.assertEqual(base64.b64decode(image), (DATA / f"{device}-{theme}.png").read_bytes())
                self.assertEqual(record, expected[theme])

    def test_matching_final_total_cannot_hide_duplicate_action(self):
        self.record["contacts"][7]["actions"][1] += 1
        self.reject("button dispatch")

    def test_short_vertical_dwell_needs_actual_scroll(self):
        self.record["contacts"][30]["scroll"] = [0]*5
        self.reject("Missing scroll handoff")

    def test_brief_unwanted_scroll_is_detected_after_return(self):
        self.record["contacts"][33]["scroll"][2] = 30
        self.reject("Viewport moved")

    def test_early_repeat_with_correct_final_quantity(self):
        self.record["contacts"][27]["steps"][0][0] = 200
        self.reject("repeat timing")

    def test_wrong_direction_inside_reversal(self):
        self.record["contacts"][29]["steps"][2][1] += 2
        self.reject("repeat direction")

    def test_dropped_recovery_tap(self):
        self.record["contacts"][32]["steps"].clear()
        self.reject("setter history")

    def test_still_cannot_replace_held_button(self):
        probe = self.record["optics"][5]
        probe["press"] = [[100, probe["beforePt"]]]
        with self.assertRaisesRegex(ValueError, "visible expansion"):
            verify["check_optics"](self.record)
