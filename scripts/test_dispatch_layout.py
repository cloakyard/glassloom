"""Regressions that must fail the Dispatch desktop replay."""
from pathlib import Path
import runpy
import unittest

import numpy as np
from PIL import Image

REPLAY = runpy.run_path(str(Path(__file__).with_name("verify-dispatch-layout.py")))


class DispatchLayoutTests(unittest.TestCase):
    def setUp(self):
        self.folder = REPLAY["ARCHIVE"] / "mac/light"
        self.rows = {row["step"]: row for row in REPLAY["read"](self.folder / "states.json")}

    def frame(self, name):
        with Image.open(self.folder / self.rows[name]["image"]) as image:
            return np.array(image.convert("RGB"))

    def test_before_windows_modal_lost_its_children(self):
        before = REPLAY["read"](REPLAY["ARCHIVE"].parent / "before/windows.json")
        for row in before["states"]:
            with self.subTest(step=row["step"]):
                top = 512 - row["status"]["detent"]
                with self.assertRaisesRegex(ValueError, "modal children|focus"):
                    REPLAY["check_peers"](row, "windows", row["status"], top)

    def test_drag_preview_must_move_before_commit(self):
        self.assertEqual(self.rows["grab"]["state"]["detent"], self.rows["lift"]["state"]["detent"])
        with self.assertRaisesRegex(ValueError, "height error"):
            REPLAY["check_panel"](self.frame("grab"), 2, "lift", 136, (60, 4))

    def test_cancellation_rejects_stale_release(self):
        self.rows["late"]["image"] = self.rows["lower"]["image"]
        with self.assertRaisesRegex(ValueError, "stale paint"):
            REPLAY["check_repaints"](self.folder, self.rows.values(), 2)

    def test_reader_covers_last_pixel(self):
        frame = self.frame("reader")
        frame[-1, -1] = 0
        with self.assertRaisesRegex(ValueError, "corner"):
            REPLAY["check_cover"](frame, 2, "reader")

    def test_return_focus_cannot_escape(self):
        step = self.rows["return"]
        for peer in step["ax"]:
            peer["focused"] = peer["label"] == "Reset"
        with self.assertRaisesRegex(ValueError, "focus"):
            REPLAY["check_peers"](step, "mac", step["state"], 162)

    def test_mirrored_tray_must_move(self):
        with self.assertRaisesRegex(ValueError, "button or text"):
            REPLAY["check_row"](self.frame("trailing"), 2, "rtlopen")

    def test_previous_grip_cannot_pass(self):
        before = REPLAY["ARCHIVE"].parent / "before/light-raise.png"
        with Image.open(before) as image:
            with self.assertRaisesRegex(ValueError, "grip"):
                REPLAY["check_panel"](np.asarray(image.convert("RGB")), 2, "raise", 56, (60, 4))


if __name__ == "__main__":
    unittest.main()
