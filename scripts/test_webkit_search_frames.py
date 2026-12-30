"""Require an accurate Search target through selection, typing and return."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import runpy
import unittest

grade = runpy.run_path(str(Path(__file__).with_name("check-webkit-search-frames")))


class SearchFrameTests(unittest.TestCase):
    def setUp(self):
        self.model = "iPhone-17"
        self.report = json.loads((grade["ARCHIVE"] / (self.model + ".json")).read_text())
        self.trial = self.report["records"]

    def check(self):
        with redirect_stdout(io.StringIO()):
            grade["verify"](self.report, self.model)

    def reject(self):
        with self.assertRaises(ValueError):
            self.check()

    def test_allow_webkit_fix_to_transformed_host(self):
        self.report["frames"] = [row["face"] for row in self.trial["cases"]]
        self.check()

    def test_reject_oversized_zoom_accessibility_frame(self):
        self.report["frames"][-1][2] += 100
        self.reject()

    def test_reject_changed_face(self):
        self.trial["cases"][-1]["face"][0] += 10
        self.trial["cases"][-1]["field"][0] += 10
        self.report["frames"][-1][0] += 10
        self.reject()

    def test_require_named_input_tap_to_land_in_field(self):
        self.trial["touches"][-1][1] -= 100
        self.reject()

    def test_reject_corner_press_outside_the_rounded_field(self):
        x, y, _, _ = self.trial["selected"]["field"]
        self.trial["touches"][-1] = [None, x + 5, y + 5]
        self.reject()

    def test_require_live_glass(self):
        self.trial["cases"][-1]["live"] = False
        self.reject()

    def test_reject_keyboard_overlap_while_typing(self):
        self.trial["inputs"][1]["field"][1] += 20
        self.reject()

    def test_reject_expanded_frame_after_return(self):
        self.report["editor"]["restored"][2] += 20
        self.reject()

    def test_require_return_focus(self):
        self.trial["restored"]["focus"] = "term"
        self.reject()


class SearchReturnTests(unittest.TestCase):
    def setUp(self):
        self.model = "iPhone-17"
        self.report = json.loads((grade["RETURN"] / (self.model + ".json")).read_text())
        self.trial = self.report["records"]

    def reject(self):
        with redirect_stdout(io.StringIO()), self.assertRaises(ValueError):
            grade["verify"](self.report, self.model, require_all=True)

    def test_reject_previous_transformed_bounds(self):
        old = json.loads((grade["GAP"] / (self.model + ".json")).read_text())
        self.report["frames"][0] = old["frames"][0]
        self.reject()

    def test_reject_lost_lift(self):
        self.trial["lift"]["max"] = 1
        self.reject()

    def test_require_returned_accessibility_bounds(self):
        self.report["returned"][2] += 40
        self.reject()

    def test_reject_unsettled_face(self):
        self.trial["lift"]["rest"][2] += 10
        self.reject()

    def test_require_trusted_drag_origin(self):
        for touch in (["next", 326, 803], ["find", 220, 803]):
            with self.subTest(touch=touch):
                self.trial["touches"][0] = touch
                self.reject()

    def test_check_final_combined_host(self):
        self.report["frames"][-1][0] -= 50
        self.reject()
