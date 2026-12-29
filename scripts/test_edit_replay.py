"""Reject stale editor crops independently of the desktop capture tools."""
from pathlib import Path
import runpy
import unittest

import numpy as np

replay = runpy.run_path(str(Path(__file__).with_name("edit_replay.py")))
check = replay["check_restored_paint"]


def frames(height=10):
    # Synthetic ink widths distinguish the original lines, "p" and each paste.
    widths = {"": (), "p": (8,), replay["TRAIL"]: (48,), replay["ROUTE"]: (56, 60, 52),
              "A  B C D": (28,), "A\nB\tC\nD": (14, 18, 10)}
    crops = {}
    for stage, _, text, selected in replay["sequence"]("touch_edit"):
        image = np.full((3 * height + 6, 72, 3), 255, dtype=np.int16)
        for line, width in enumerate(widths[text]):
            y = 3 + line * height
            if selected:
                image[y:y+height, 2:4+width] = (186, 214, 251)
            image[y+2:y+height-2, 3:3+width] = 32
        crops[stage] = image
    return crops


class EditReplayTest(unittest.TestCase):
    def test_caret_blink_and_host_line_heights(self):
        for height in (10, 19):
            crops = frames(height)
            crops["pasted"][3:3+height, 11:13] = 0
            for app in replay["SCENES"]:
                with self.subTest(app=app, height=height):
                    check(app, crops)

    def test_stale_frames_do_not_count_as_edits(self):
        for stage, stale in (("pasted", "cut"), ("undo-lines", "redo-lines"),
                             ("replace-lines", "focused"), ("redo-lines", "focused"),
                             ("field-mixed", "pasted"), ("field-restored", "accent-selected"),
                             ("document-mixed", "redo-lines"), ("document-restored", "all-lines"),
                             ("protected-cut", "cut")):
            with self.subTest(stage=stage):
                crops = frames()
                crops[stage] = crops[stale]
                with self.assertRaises(AssertionError):
                    check("touch_edit", crops)

    def test_each_pasted_line_must_change(self):
        for line in range(3):
            with self.subTest(line=line):
                crops = frames()
                band = slice(3 + line * 10, 3 + (line + 1) * 10)
                crops["document-mixed"][band] = crops["redo-lines"][band]
                with self.assertRaises(AssertionError):
                    check("touch_edit", crops)


if __name__ == "__main__":
    unittest.main()
