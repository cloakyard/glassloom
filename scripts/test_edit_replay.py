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
    def test_uia_caret_tracks_selection_end(self):
        check_carets = replay["check_uia_carets"]
        crops = frames()
        rows = {"typed": dict(field="Find places", value="p", selected=""),
                "selected": dict(value="p", selected="p", rectangles=[dict(x=2, y=3, w=10, h=10)])}
        caret = dict(x=12, y=3, w=0, h=10)
        rows["typed"]["rectangles"] = [caret]
        check_carets(rows, crops)
        for bad in ([], [caret, caret], [dict(caret, x=2)], [dict(caret, y=13)],
                    [dict(caret, w=2)], [dict(caret, x=-1)], [dict(caret, h=0)]):
            with self.subTest(bad=bad), self.assertRaises(AssertionError):
                rows["typed"]["rectangles"] = bad
                check_carets(rows, crops)

    def test_mixed_document_caret_uses_final_line(self):
        check_carets = replay["check_uia_carets"]
        lines = [dict(x=2, y=y, w=50, h=10) for y in (3, 13, 23)]
        caret = dict(x=13, y=23, w=0, h=10)
        rows = {"all-lines": dict(value="abc", selected="abc", rectangles=lines),
                "document-mixed": dict(field="Route", value="A\nB\tC\nD", selected="", rectangles=[caret])}
        check_carets(rows, frames())
        for bad in (dict(caret, y=3), dict(caret, x=25)):
            with self.subTest(bad=bad), self.assertRaises(AssertionError):
                rows["document-mixed"]["rectangles"] = [bad]
                check_carets(rows, frames())

    def test_atspi_rejects_incorrect_role_and_protected_content(self):
        check_focus = replay["check_atspi_focus"]
        row = dict(focus="Gate code", role="password text", textInterface=False,
                   children=0, range="selection code 0 5")
        check_focus("touch_edit", "protected-copy", row)
        for changed in (dict(role="entry"), dict(value="private"), dict(selection=[]),
                        dict(textInterface=True), dict(children=1), dict(focus="Route")):
            with self.subTest(changed=changed), self.assertRaises(AssertionError) as caught:
                check_focus("touch_edit", "protected-copy", dict(row, **changed))
            self.assertNotIn("private", str(caught.exception))
        with self.assertRaises(AssertionError):
            check_focus("library", "typed", dict(focus="Find places", role="button"))

    def test_render_trace_allows_coalesced_clicks_but_requires_commits(self):
        check_events = replay["check_trail_selections"]
        title = ["11 11", "0 11", "1 1", "0 1", "0 0", "0 1", "0 0", "0 1", "0 0", "1 1", "0 0", "1 1"]
        lines = [f"selection title {span}" for span in title]
        lines += [f"selection route {span}" for span in ["0 42", "1 1", "0 42", "1 1"]]
        lines += ["selection code 0 5", "selection title 8 8", "selection title 0 1",
                  "selection route 7 7", "selection route 0 1"]
        self.assertEqual(len(check_events(lines)), 21)
        lines[12:12] = ["selection route 11 11"]
        self.assertEqual(len(check_events(lines)), 22)
        for bad in (lines[1:], lines[:-1], lines + ["selection code 5 5"],
                    lines[:-4] + ["selection title 7 7"] + lines[-3:]):
            with self.assertRaises(AssertionError):
                check_events(bad)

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
