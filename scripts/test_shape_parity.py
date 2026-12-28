"""Refuse stale host, keyboard and focus data even when artwork remains correct."""
from copy import deepcopy
from pathlib import Path
import runpy
import unittest

grade = runpy.run_path(str(Path(__file__).with_name("verify-shape-parity.py")))
suite = grade["load"]("shapes")
web = grade["PROOF"] / "web/chromium/light"
trace = grade["read"](web / "trace.json")


class ShapeParity(unittest.TestCase):
    def test_no_role_or_focus_on_canvas(self):
        grade["check_decorations"]("canvas(layout, paint).size_full()")
        for call in ("role(Role::Button)", "track_focus(&focus)", "on_click(click)", "paint_windows_accessibility(peer)"):
            with self.subTest(call=call), self.assertRaises(AssertionError):
                grade["check_decorations"](f"canvas(layout, paint).{call}")

    def test_window_cannot_hide_an_interactive_child(self):
        record = grade["read"](grade["PROOF"] / "mac/shapes-gpui.json")
        grade["check_window"](record, False, "shapes")
        for field, value in (("role", "AXImage"), ("focused", True), ("actions", ["AXPress"])):
            trial = deepcopy(record)
            trial["tree"]["children"][-1][field] = value
            with self.subTest(field=field), self.assertRaises(AssertionError):
                grade["check_window"](trial, False, "shapes")

    def test_atspi_missing_window_and_spurious_children(self):
        record = grade["read"](grade["PROOF"] / "linux/dark/wayland-2/shapes/tree.json")
        args = "wayland", "shapes", "dark", 2
        grade["check_atspi"](record, *args)
        for key, value in (("actions", ["click"]), ("children", [{"role": "image"}]), ("focused", False)):
            trial = deepcopy(record)
            trial["states"][1]["tree"]["children"][0][key] = value
            with self.subTest(field=key), self.assertRaises(AssertionError):
                grade["check_atspi"](trial, *args)
        record["states"][0]["tree"]["children"].clear()
        with self.assertRaises(AssertionError):
            grade["check_atspi"](record, *args)

    def test_atspi_tab_and_c_must_reach_the_right_pixels(self):
        from unittest.mock import patch
        folder = grade["PROOF"] / "linux/light/x11-1/shapes"
        reader = suite["read"]
        for stale in ("tab", "changed"):
            def swapped(path, scale):
                if path.stem == stale:
                    path = path.with_name("changed.png" if stale == "tab" else "initial.png")
                return reader(path, scale)
            with self.subTest(stale=stale), patch.dict(suite, {"read": swapped}), self.assertRaises(AssertionError):
                grade["linux_frames"](folder, "x11", "shapes", "light", 1, suite)

    def test_incorrect_accessibility_or_geometry(self):
        grade["check_trace"](trace, "chromium", suite)
        for fault in ("image-focus", "name", "tab", "stretch", "miss", "opaque"):
            trial = deepcopy(trace)
            artwork, geometry = trial["artwork"], trial["geometry"]
            if fault == "image-focus":
                artwork["ax"]["images"][0][2] = True
            elif fault == "name":
                geometry["ax"][3][1] = "Ellipse"
            elif fault == "tab":
                geometry["keyboard"].pop()
            elif fault == "stretch":
                geometry["groups"]["tall"][3][4] = 88
            elif fault == "miss":
                geometry["hits"][4] = "rounded"
            else:
                artwork["mode"] = geometry["mode"] = "Opaque"
            with self.subTest(fault=fault), self.assertRaises(AssertionError):
                grade["check_trace"](trial, "chromium", suite)

    def test_missing_moved_and_broken_rings(self):
        rest, circle, other = [suite["read"](web / "shapes" / (name + ".png"), 2)
                               for name in ("wide", "focus-circle", "focus-capsule")]
        bounds = trace["geometry"]["groups"]["wide"][3]
        grade["ring"](rest, circle, bounds)
        broken = circle.copy()
        broken[254:264, 196:206] = rest[254:264, 196:206]
        for name, trial in (("missing", rest), ("moved", other), ("gap", broken)):
            with self.subTest(fault=name), self.assertRaises(AssertionError):
                grade["ring"](rest, trial, bounds)
