"""The sidebar grader must reject a correct model with incorrect painted or accessible state."""
import json
import runpy
import tempfile
import unittest
from pathlib import Path

from PIL import Image

study = runpy.run_path(str(Path(__file__).with_name("verify-sidebar.py")))
ROOT = study["REFERENCE"]


class SidebarTest(unittest.TestCase):
    def frame(self, name):
        return study["read"](ROOT/"light/swiftui"/(name+".png"), 2)

    def test_corner_transparency_cannot_create_an_orphan_marker(self):
        frame = Image.new("RGBA", (520, 384))
        frame.putpixel((1, 374), (255, 0, 0, 1))
        frame.putpixel((2, 374), (255, 0, 0, 255))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "edge.png"
            frame.save(path)
            rgb = study["read"](path, 1, metal=True)
            self.assertEqual(rgb[342, 1].tolist(), [1, 0, 0])
            self.assertEqual(rgb[342, 2].tolist(), [255, 0, 0])

    def test_hidden_selection_must_not_highlight_replacement(self):
        image = self.frame("hidden")
        image[320:384, 300:380] = self.frame("recent")[320:384, 300:380]
        with self.assertRaises(AssertionError):
            study["measure"](image, 2, "hidden", 4, "light")

    def test_reorder_must_move_the_id(self):
        image = self.frame("moved")
        image[84:108, 50:74] = self.frame("initial")[84:108, 50:74]
        with self.assertRaises(AssertionError):
            study["measure"](image, 2, "moved", 2, "light")

    def test_count_and_empty_badge_are_distinct(self):
        for name, selected, y, source in [("initial", 1, 48, 80), ("initial", 1, 80, 48)]:
            image = self.frame(name)
            image[2*y-20:2*y+20, 390:468] = image[2*source-20:2*source+20, 390:468]
            with self.assertRaises(AssertionError):
                study["measure"](image, 2, name, selected, "light")

    def test_closed_chevron_cannot_pass_for_an_open_branch(self):
        image = self.frame("projects")
        image[340:364, 24:48] = self.frame("hidden")[340:364, 24:48]
        with self.assertRaises(AssertionError):
            study["measure"](image, 2, "projects", 4, "light")

    def test_selected_label_cannot_replace_an_accessible_tree_item(self):
        report = json.loads((ROOT/"linux/light/wayland-2/access.json").read_text())
        child = next(item for item in report["ax-select"] if item["name"] == "Icons")
        child["role"] = "label"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path/"access.json").write_text(json.dumps(report))
            with self.assertRaises(AssertionError):
                study["access"](path)
