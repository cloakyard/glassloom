"""Negative cases for still and moving panel observations and restart accounting."""
import json
from pathlib import Path
import runpy
import unittest

HERE = Path(__file__).resolve().parent
study = runpy.run_path(str(HERE / "check.py"))


class Restart(unittest.TestCase):
    def setUp(self):
        rows = json.loads((HERE / "live/captures.json").read_text())
        self.still, self.moving = (e["samples"] for e in rows[:2])
        path = HERE / "live/forward-3000-120-3-still.json"
        self.trace = json.loads(path.read_text())

    def test_mislabeled_animation(self):
        for samples, mode in ((self.still, "moving"), (self.moving, "still")):
            with self.assertRaises(AssertionError):
                study["check_panel"](samples, mode)

    def test_stalled_or_occluded(self):
        self.still[-1][-1] = 0
        with self.assertRaises(AssertionError):
            study["check_panel"](self.still, "still")
        for row in self.moving[22:44]:
            row[1] = 98
        with self.assertRaises(AssertionError):
            study["check_panel"](self.moving, "moving")

    def test_first_change_counts_the_whole_delay(self):
        result = study["measure"](self.trace, 120, 3, 3000, {})
        self.assertEqual(result["missing"], [73, 74, 75])
        self.assertEqual(result["first_step"], 76)
        shown = min(row["presented"] for row in self.trace["drawables"]
                    if row["x"] == -152 and row["presented"])
        self.assertEqual(result["first_change_ms"], round(shown - self.trace["wheel_queued"][72][1], 3))

    def test_mislabeled_pause_or_depth(self):
        for args in [(120, 2, 3000), (120, 3, 420), (60, 3, 3000)]:
            with self.assertRaises(AssertionError):
                study["measure"](self.trace, *args, {})


if __name__ == "__main__":
    unittest.main()
