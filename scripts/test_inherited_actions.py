"""Reject stale or misrouted observations in the desktop corner replay."""

import runpy
import shutil
import tempfile
import unittest
from pathlib import Path

from PIL import Image

study = runpy.run_path(str(Path(__file__).with_name("capture-inherited-corners.py")))
MAC = study["ARCHIVE"] / "mac"


class InheritedActions(unittest.TestCase):
    def test_recording(self):
        result = study["measure"](MAC, "mac")
        self.assertEqual(result["finalCounters"], [2, 2, 3])
        self.assertEqual(result["resolvedCorners"], result["renderSamples"] * 6 * 4)
        self.assertTrue(result["clockRestored"])

    def reject(self, step, change):
        rows = study["READ"](MAC / "states.json")
        change(next(row for row in rows if row["step"] == step))
        with self.assertRaises(AssertionError):
            study["verify_states"]("mac", rows)

    def test_click_outside_rounded_corner(self):
        for column, name in enumerate(("Outer", "Inset", "RTL")):
            with self.subTest(name=name):
                self.reject(
                    name.lower() + "Outside",
                    lambda row, i=column, label=name: row["peers"][i].update(
                        label=f"{label} 1"
                    ),
                )

    def test_wrong_focus_owner(self):
        def retain_outer(row):
            row["peers"][0]["focused"] = True
            row["peers"][1]["focused"] = False

        self.reject("insetInside", retain_outer)

    def test_duplicate_focus(self):
        self.reject("rtlSpace", lambda row: row["peers"][0].update(focused=True))

    def test_press_then_drag_off_does_not_activate(self):
        for step in ("press", "leave", "cancel"):
            with self.subTest(step=step):
                self.reject(step, lambda row: row["peers"][0].update(label="Outer 3"))

    def test_space_missed_after_tab(self):
        self.reject("activate", lambda row: row["peers"][2].update(label="RTL 2"))

    def test_accessible_bounds_overlap(self):
        def overlap(row):
            row["peers"][1]["frame"] = row["peers"][0]["frame"]

        self.reject("restore", overlap)

    def test_missing_clock_event(self):
        rows = study["READ"](MAC / "states.json")
        with self.assertRaises(AssertionError):
            study["verify_states"](
                "mac", [row for row in rows if row["step"] != "clock"]
            )

    def test_recreated_window(self):
        self.reject("clock", lambda row: row["native"][0].update(number=0))

    def test_clock_pixel_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            for name in ("host.json", "states.json", "motion.txt", "frame0.png"):
                shutil.copyfile(MAC / name, folder / name)
            with Image.open(MAC / "clock.png") as image:
                # One changed least significant bit on the live row must fail.
                point = (image.width // 2, image.height * 5 // 8)
                r, g, b = image.getpixel(point)
                image.putpixel(point, (r, g ^ 1, b))
                image.save(folder / "clock.png")
            with self.assertRaises(AssertionError):
                study["measure"](folder, "mac")


class InheritedMotion(unittest.TestCase):
    def setUp(self):
        self.trace = (MAC / "motion.txt").read_text().splitlines()

    def reject(self, lines):
        with self.assertRaises(AssertionError):
            study["verify_motion"](lines)

    def test_missing_live_tile(self):
        self.reject(self.trace[:-1])

    def test_duplicate_render_timestamp(self):
        self.reject(self.trace[:6] + self.trace)

    def test_duplicate_live_tile(self):
        self.trace[5] = self.trace[4]
        self.reject(self.trace)

    def test_stale_time_on_one_tile(self):
        fields = self.trace[11].split()
        fields[1] = self.trace[5].split()[1]
        self.trace[11] = " ".join(fields)
        self.reject(self.trace)

    def test_last_frame_dropped(self):
        self.reject(self.trace[:-6])

    def test_skipped_reversal_peak(self):
        # Preserve whole frames at both ends while omitting the turn.
        self.reject(
            [line for line in self.trace if abs(int(line.split()[1]) - 420000) > 125000]
        )

    def test_nonfinite_radius(self):
        fields = self.trace[3].split()
        fields[-1] = "nan"
        self.trace[3] = " ".join(fields)
        self.reject(self.trace)

    def test_live_radius_stalls_during_motion(self):
        # Keep a valid timestamp and layout, but freeze only the live child.
        peak = max(
            range(3, len(self.trace), 6), key=lambda i: float(self.trace[i].split()[-1])
        )
        fields = self.trace[peak].split()
        fields[-4:] = self.trace[3].split()[-4:]
        self.trace[peak] = " ".join(fields)
        self.reject(self.trace)

    def test_rtl_corners_swapped(self):
        fields = self.trace[-1].split()
        fields[-4], fields[-3] = fields[-3], fields[-4]
        self.trace[-1] = " ".join(fields)
        self.reject(self.trace)

    def test_rtl_trailing_edge_moves(self):
        fields = self.trace[-1].split()
        fields[5] = str(float(fields[5]) - 1)
        self.trace[-1] = " ".join(fields)
        self.reject(self.trace)


if __name__ == "__main__":
    unittest.main()
