"""Prove that a matching detent alone cannot pass the touch replay."""
import json
from pathlib import Path
import runpy
import unittest

grade = runpy.run_path(str(Path(__file__).with_name("check-webkit-touch-scale")))


class TouchScaleTests(unittest.TestCase):
    def setUp(self):
        self.model = grade["MODELS"][0]
        self.report = json.loads((grade["ARCHIVE"] / (self.model + ".json")).read_text())
        self.current = self.report["records"]["current"]

    def reject(self):
        with self.assertRaises(ValueError):
            grade["verify"](self.report, self.model)

    def test_double_travel_without_commit(self):
        self.current["drags"][0]["travel"] *= 2
        self.reject()

    def test_duplicate_selection(self):
        self.current["drags"][1]["changes"].append(True)
        self.reject()

    def test_unexpected_click_before_next_press(self):
        self.current["focus"].insert(3, ["click", "dialog", "dialog"])
        self.reject()

    def test_lost_focus_despite_restoration(self):
        self.current["sheets"][1]["focus"] = "dialog"
        self.reject()

    def test_expansion_without_safe_padding(self):
        self.current["expanded"]["padding"] = 0
        self.reject()

    def test_shift_with_unchanged_height(self):
        for key in ("box", "handle"):
            self.current["expanded"][key][1] -= 8
        self.reject()


if __name__ == "__main__":
    unittest.main()
