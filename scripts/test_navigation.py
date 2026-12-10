"""Reject stale visual destinations even if the path log looks correct."""
import json
import runpy
import tempfile
import unittest
from pathlib import Path

study = runpy.run_path(str(Path(__file__).with_name("verify-navigation.py")))
ROOT = study["REFERENCE"]/"light/swiftui"


class NavigationTest(unittest.TestCase):
    def test_extra_callback_on_reselect(self):
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory)
            (dest/"states.txt").write_bytes((ROOT/"states.txt").read_bytes())
            events = (ROOT/"events.txt").read_text().splitlines()
            events.insert(-2, events[-3])
            (dest/"events.txt").write_text("\n".join(events)+"\n")
            with self.assertRaisesRegex(AssertionError, "events"):
                study["check_trace"](dest)

    def test_hidden_path_must_survive_tab_switch(self):
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory)
            states = (ROOT/"states.txt").read_text().replace("folders tab=1 path=1/2", "folders tab=1 path=")
            (dest/"states.txt").write_text(states)
            with self.assertRaisesRegex(AssertionError, "states"):
                study["check_trace"](dest)

    def test_stale_frames(self):
        for expected, stale in [("restore", "album"), ("collapsed", "favorites"),
                                ("retained", "folders"), ("cancel", "album")]:
            with self.subTest(expected=expected):
                image = study["read"](ROOT/(stale+".png"), 2)
                with self.assertRaises(AssertionError):
                    study["measure"](image, 2, "light", expected)

    def test_wrong_tab_with_correct_detail(self):
        image = study["read"](ROOT/"library.png", 2)
        image[:46] = study["read"](ROOT/"retained.png", 2)[:46]
        with self.assertRaisesRegex(AssertionError, "library"):
            study["measure"](image, 2, "light", "library")

    def test_stale_sidebar_with_correct_detail(self):
        image = study["read"](ROOT/"favorites.png", 2)
        image[:, :350] = study["read"](ROOT/"folders.png", 2)[:, :350]
        with self.assertRaisesRegex(AssertionError, "favorites"):
            study["measure"](image, 2, "light", "favorites")


class NavigationAccessTest(unittest.TestCase):
    compare = staticmethod(runpy.run_path(str(Path(__file__).with_name("verify-windows-navigation.py")))["controls"])

    def report(self):
        path = study["REFERENCE"]/"focus/keyboard-off/light/swiftui/root.json"
        return json.loads(path.read_text())

    def test_visual_selection_cannot_substitute_for_accessible_selection(self):
        report = self.report()
        next(c for c in report["controls"] if c["name"] == "Folders")["selected"] = True
        with self.assertRaises(AssertionError):
            self.compare(report, study["STATES"]["root"], False, native=True)

    def test_only_the_visible_route_can_advertise_an_action(self):
        report = self.report()
        report["controls"].append(dict(role="AXButton", name="View photo", enabled=True))
        with self.assertRaises(AssertionError):
            self.compare(report, study["STATES"]["root"], False, native=True)


    def test_text_fringe_cannot_register_as_a_focus_ring(self):
        verifier = runpy.run_path(str(Path(__file__).with_name("verify-navigation-focus.py")))
        image = study["read"](ROOT/"root.png", 2)
        image[475:478, 619:625] = (0, 90, 255)
        with self.assertRaises(AssertionError):
            verifier["ring"](image, 2, verifier["TARGETS"]["link"])


    def test_window_focus_after_keyboard_push_fails_matched_replay(self):
        verifier = runpy.run_path(str(Path(__file__).with_name("verify-navigation-focus.py")))
        root = study["REFERENCE"]
        with self.assertRaisesRegex(AssertionError, "opened-space"):
            verifier["compare"](root/"windows/before-focus/light/focus",
                                root/"focus/keyboard-on/light/swiftui", "light", require_match=True)
