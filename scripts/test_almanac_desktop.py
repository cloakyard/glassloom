"""Reject mismatched binding, pixel and peer state in the mounted calendar."""
import copy
from pathlib import Path
import runpy
import unittest

study = runpy.run_path(str(Path(__file__).with_name("verify-almanac-desktop.py")))
root = study["ARCHIVE"]


class CalendarStudy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mac = {r["step"]: r["ax"] for r in study["read"](root / "mac/light/states.json")}
        cls.windows = {r["step"]: r["peers"] for r in study["read"](root / "windows/almanac/states.json")}

    def reject(self, step, label, **fields):
        peers = copy.deepcopy(self.mac[step])
        peer = next(p for p in peers if p["label"] == label and p["frame"][0] > 344)
        peer.update(fields)
        with self.assertRaises(AssertionError):
            study["check_peers"](step, peers, "mac")

    def test_blocked_day(self):
        self.reject("unavailable", "February 14, 2024", enabled=True)

    def test_lost_return_selection(self):
        self.reject("retained", "February 15, 2024", value=0)

    def test_two_calendars_must_be_distinguishable(self):
        self.reject("browse", "February 6, 2024", frame=[123, 216, 30, 30])

    def test_stale_direction(self):
        self.reject("mirrored", "February 6, 2024", frame=[455, 216, 30, 30])

    def test_help_focus(self):
        self.reject("outside", "Calendar help", focused=False)

    def test_modal_menu_does_not_expose_background(self):
        with self.assertRaises(AssertionError):
            study["check_peers"]("menu", self.windows["menu"] + self.windows["cancel"], "windows")

    def test_typeahead_highlight(self):
        with self.assertRaises(AssertionError):
            study["check_peers"]("find", self.windows["menu"], "windows")

    def test_stale_pixels(self):
        from unittest.mock import patch
        model = study["MODEL"]
        original = model["rgb"]
        folder = root / "mac/light"
        stale = original(folder / "winter.png")
        with patch.dict(model, rgb=lambda _: stale), self.assertRaises(AssertionError):
            study["grade"](folder, "mac")
