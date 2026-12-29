"""Negative cases for desktop shape interaction evidence."""

import runpy
import tempfile
import unittest
from pathlib import Path

from PIL import Image

study = runpy.run_path(str(Path(__file__).with_name("capture-shape-masks.py")))


class ShapeActions(unittest.TestCase):
    def reject(self, host, step, mutate):
        rows = study["read"](study["ACTIONS"] / host / "states.json")
        mutate(next(row for row in rows if row["step"] == step))
        with self.assertRaises(AssertionError):
            study["verify_states"](host, rows)

    def test_outside_hit(self):
        self.reject(
            "windows",
            "ellipseOutside",
            lambda row: row["peers"][0].update(name="Ellipse 1"),
        )

    def test_lost_focus(self):
        self.reject(
            "mac-dark",
            "concentricInside",
            lambda row: row["peers"][2].update(focused=False),
        )

    def test_extra_peer(self):
        self.reject("mac", "tab", lambda row: row["peers"].append(row["peers"][0]))

    def test_recreated_window(self):
        self.reject("mac", "restore", lambda row: row["native"][0].update(number=0))

    def test_overlap(self):
        self.reject(
            "linux",
            "unevenSpace",
            lambda row: row["peers"][1].update(bounds=[95, 658, 86, 28]),
        )

    def test_drag_fires(self):
        self.reject(
            "linux", "cancel", lambda row: row["peers"][0].update(name="Ellipse 3")
        )

    def test_wrong_tab_order(self):
        self.reject("windows", "tab", lambda row: row["peers"][2].update(focused=True))

    def test_missed_key(self):
        self.reject(
            "mac", "activate", lambda row: row["peers"][2].update(label="Concentric 2")
        )

    def test_clipped_x11_window(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            (source / "shapes").mkdir()
            (source / "host.json").write_text('{"scale": 1}')
            (source / "shapes/states.json").write_text("[]")
            Image.new("RGB", (480, 700)).save(source / "shapes/masks0.png")
            with self.assertRaisesRegex(ValueError, "full 480 × 704"):
                study["archive"]("linux", source, source / "archive")

    def test_stale_last_row(self):
        initial = study["MASKS"] / "linux/masks0.png"
        with tempfile.TemporaryDirectory() as d, Image.open(initial) as frame:
            path = Path(d) / "changed.png"
            frame.putpixel(
                (479, 639), tuple(255 - c for c in frame.getpixel((479, 639)))
            )
            frame.save(path)
            with self.assertRaises(AssertionError):
                study["verify_restore"](initial, path, 1)
