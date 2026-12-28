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


    def test_linux_compact_column_regression(self):
        # Replacing only the new Friday cell with the old layout must
        # fail even though the original 4 pt comparison would pass.
        check = grade["check_pitch"]
        points = grade["reference"]()
        baseline = grade["load"](grade["OUT"] / "offsets.json")
        for scale in (1, 2):
            path = grade["PITCH"] / f"wayland-{scale}.png"
            changed = grade["rgb"](path).copy()
            before, after = np.hsplit(np.vsplit(changed, 6)[-1], 2)
            after[:] = before if scale == 1 else np.roll(after, 1, axis=1)

            def pixels(source):
                return changed if source == path else grade["rgb"](source)

            with self.subTest(scale=scale), patch.dict(check.__globals__, rgb=pixels):
                with self.assertRaises(AssertionError):
                    check(points, baseline)

    def test_wayland_rejects_a_shifted_target_or_paint(self):
        vm = runpy.run_path(str(Path(__file__).with_name("verify-vm-almanac.py")))
        folder = grade["OUT"].parent / "arm-replay"
        markers = grade["load"](folder / "results.json")["linux"]["markers"]
        check = vm["check_wayland"]
        controls = grade["load"](folder / "wayland/controls.json")
        leap, = [row for row in controls["smallLeap"] if row["focused"]]
        leap["box"][0] += 1
        with patch.dict(vm["picker"], load=lambda _: controls), self.assertRaises(AssertionError):
            check(folder / "wayland", markers)

        def shifted(path):
            image = grade["rgb"](path)
            return np.roll(image, 1, axis=0) if path.stem == "smallLeap" else image

        with patch.dict(vm["picker"], rgb=shifted), self.assertRaises(AssertionError):
            check(folder / "wayland", markers)


if __name__ == "__main__":
    unittest.main()
