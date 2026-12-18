"""Check that plausible logs cannot hide stale search pixels."""
import json
import runpy
import unittest
from pathlib import Path

study = runpy.run_path(str(Path(__file__).with_name("verify-search.py")))
ROOT = study["REFERENCE"]/"light/gpui"


def read(name):
    return study["read"](ROOT/(name+".png"), 2, metal=True)


class SearchTest(unittest.TestCase):
    def test_windows_focus_must_follow_the_painted_suggestion(self):
        windows = runpy.run_path(str(Path(__file__).with_name("verify-windows-search-scroll.py")))
        folder = study["REFERENCE"]/"windows/light"
        states = json.loads((folder/"observations.json").read_text())["states"]
        reports = {s["state"]: s["automation"] for s in states}
        frame = study["measure"](study["read"](folder/"second.png", 1), 1, "second", False)
        report = reports["second"]
        windows["search_focus"]("second", report, frame)
        # Keeping focus on the edit, or reporting the previous row, can both
        # leave the screenshots and the typed query unchanged.
        for stale in ("prefix", "next"):
            with self.subTest(focus=stale), self.assertRaises(AssertionError):
                windows["search_focus"]("second", {**report, "focused": reports[stale]["focused"]}, frame)
        with self.assertRaises(AssertionError):
            windows["search_focus"]("second", {**report, "controls": reports["next"]["controls"]}, frame)

    def test_stale_focus_or_results(self):
        for expected, stale in [("cancel", "focus"), ("second", "next"),
                                ("submit", "narrow"), ("complete", "prefix"), ("miss", "clear")]:
            with self.subTest(expected=expected), self.assertRaises(AssertionError):
                study["measure"](read(stale), 2, expected, False)

    def test_escape_must_retract_scope_even_when_focus_ring_disappears(self):
        image = read("focus")
        image[:100] = read("cancel")[:100]
        with self.assertRaises(AssertionError):
            study["measure"](image, 2, "cancel", False)

    def test_selected_scope_is_independent_of_results(self):
        image = read("water")
        image[110:165, :200] = read("focus")[110:165, :200]
        with self.assertRaises(AssertionError):
            study["measure"](image, 2, "water", False)

    def test_empty_state_requires_description(self):
        image = read("miss")
        image[592:650] = image[710]
        with self.assertRaises(AssertionError):
            study["measure"](image, 2, "miss", False)

    def test_one_submission_per_return(self):
        self.assertEqual(study["expected"]("complete", False)[2], 1)
        self.assertEqual(study["expected"]("submit", False)[2], 2)
        self.assertEqual(study["expected"]("complete", True)[2], 2)
