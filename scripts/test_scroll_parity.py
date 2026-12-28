"""Catch a lost scroll owner or hidden keyboard target, even when the last item is correct."""
from pathlib import Path
import runpy
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
checks = runpy.run_path(str(Path(__file__).with_name("verify-scroll-parity.py")))


class ScrollParity(unittest.TestCase):
    def setUp(self):
        self.keys = checks["load"](checks["PROOF"] / "scroll.json")["chromium"]["light"]["keyboard"]
        self.native = dict(before=[0, 1, 50], after=[1, 1, 50], events=["On"], scrollPt=0)
        self.web = dict(before=[0, 1, 50], after=[1, 1, 50], changes=[["Toggle", 1]], earlyActions=0, scroll=0)

    def test_saved_and_valid(self):
        checks["focus"](self.keys)
        checks["outcome"](self.native, self.web)

    def test_page_down_moved_selection_without_scrolling(self):
        self.keys[1]["offset"] = 0
        with self.assertRaises(AssertionError):
            checks["focus"](self.keys)

    def test_cropped_by_pinned_strip(self):
        self.keys[8]["end"] += 1
        with self.assertRaises(AssertionError):
            checks["focus"](self.keys)

    def test_stale_accessibility_position(self):
        self.keys[9]["name"] = "Sample 48"
        with self.assertRaises(AssertionError):
            checks["focus"](self.keys)

    def test_focus_lost_during_recycling(self):
        self.keys[-1]["focus"] = False
        with self.assertRaises(AssertionError):
            checks["focus"](self.keys)

    def test_page_stole_drag(self):
        self.web["scroll"] = 20
        with self.assertRaises(AssertionError):
            checks["outcome"](self.native, self.web)

    def test_duplicate_action_same_value(self):
        self.web["changes"] *= 2
        with self.assertRaises(AssertionError):
            checks["outcome"](self.native, self.web)

    def test_action_before_lift(self):
        self.web["earlyActions"] = 1
        with self.assertRaises(AssertionError):
            checks["outcome"](self.native, self.web)


if __name__ == "__main__":
    unittest.main()
