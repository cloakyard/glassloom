"""Reject independent failures of the mounted Canvas study."""

import json
import runpy
import shutil
import tempfile
import unittest
from pathlib import Path

study = runpy.run_path(str(Path(__file__).with_name("verify-desktop-canvas.py")))
archive = study["ARCHIVE"]


class CanvasTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name in ("light", "swiftui"):
            shutil.copytree(archive / name, self.root / name)
        self.swift = study["read"](self.root / "swiftui/input.json")

    def reject(self, step, pattern, **changes):
        path = self.root / "light/states.json"
        rows = study["read"](path)
        next(row for row in rows if row["step"] == step).update(changes)
        path.write_text(json.dumps(rows))
        with self.assertRaisesRegex(AssertionError, pattern):
            study["study"](self.root, "light", self.swift)

    def test_overlapping_mark_selects_front(self):
        self.reject("top", "top", state={"hit": 0, "index": 0})

    def test_changed_state_without_selected_pixels(self):
        self.reject("hit", "selected mark", image="start.png")

    def test_wrong_dash_phase(self):
        read = study["BASE"]["read"]
        frame = read(self.root / "light/start.png", 2)
        frame[384:, 752:] = read(self.root / "light/next.png", 2)[384:, 752:]
        with self.assertRaisesRegex(AssertionError, "dash coverage"):
            study["compare"](frame, 0, -1, "light", 2, self.root)

    def test_clip_rejects_ink_outside_canvas(self):
        frame = study["BASE"]["read"](self.root / "light/start.png", 2).copy()
        frame[408:420, 70:80] = [38, 115, 255]
        with self.assertRaisesRegex(AssertionError, "stamp clip"):
            study["compare"](frame, 0, -1, "light", 2, self.root)

    def test_button_missing_from_accessibility_tree(self):
        self.reject("start", "start", ax=[])

    def test_accessibility_focus_without_ring(self):
        self.reject("focus", "focus", image="start.png")

    def test_contour_probe_differs_from_native(self):
        path = self.root / "light/contours/hits.txt"
        path.write_text(
            path.read_text().replace("winding-outside", "winding-inside", 1)
        )
        with self.assertRaises(AssertionError):
            study["check_contours"](self.root, "light", self.swift)
