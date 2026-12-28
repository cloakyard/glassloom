"""Negative checks for the graphical picker grader."""
import runpy
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

grade = runpy.run_path(str(Path(__file__).with_name("verify-date-picker.py")))


class DatePickerTests(unittest.TestCase):
    def test_wrong_date_and_shifted_marker(self):
        points = grade["reference"]()
        slot = grade["rgb"](grade["OUT"] / "mac/smallLeap.png")
        grade["compare"](points, "leap", slot, 2)
        with self.assertRaises(AssertionError):
            grade["compare"](points, "earlier", slot, 2)
        with self.assertRaises(AssertionError):
            grade["compare"](points, "leap", np.roll(slot, 10, axis=1), 2)

    def test_stale_accessible_value(self):
        reference = grade["reference"]
        meta = grade["load"](grade["OUT"] / "swiftui/conditions.json")
        next(row for row in meta["rows"] if row["name"] == "leap")["accessible"] = "2024-02-28"
        with patch.dict(reference.__globals__, load=lambda _: meta), self.assertRaises(AssertionError):
            reference()

    def test_duplicate_change_on_range_shrink(self):
        check = grade["web"]
        report = grade["load"](grade["OUT"] / "web/chromium/report.json")
        report["rows"][-1]["changes"].append("2024-02-05")
        points = grade["reference"]()
        with patch.dict(check.__globals__, load=lambda _: report), self.assertRaises(AssertionError):
            check("chromium", points)


if __name__ == "__main__":
    unittest.main()
