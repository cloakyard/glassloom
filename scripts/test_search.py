"""Check that plausible logs cannot hide stale search pixels."""
import runpy
import unittest
from pathlib import Path

study = runpy.run_path(str(Path(__file__).with_name("verify-search.py")))
ROOT = study["REFERENCE"]/"light/gpui"


def read(name):
    return study["read"](ROOT/(name+".png"), 2, metal=True)


class SearchTest(unittest.TestCase):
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
