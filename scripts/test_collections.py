"""Catch swapped item identity, false virtualization and sub-point clipping errors."""
import runpy
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

study = runpy.run_path(str(Path(__file__).with_name("verify-collections.py")))
ROOT = study["REFERENCE"]


class CollectionsTest(unittest.TestCase):
    def test_grid_span_and_clipped_edge(self):
        ids, _ = study["expected"]("initial")
        for x, y in ((328, 290), (44, 291)):
            image = study["read"](ROOT/"light/gpui/initial.png", 2, True)
            image[2*y, 2*x] = image[62, 0]
            with self.assertRaises(AssertionError):
                study["check_pixels"](image, ids, "light", 2)

    def test_wrong_item_at_same_location(self):
        ids, _ = study["expected"]("center")
        image = study["read"](ROOT/"dark/gpui/center.png", 2, True)
        image[328, 304] = image[328, 400]
        with self.assertRaises(AssertionError):
            study["check_pixels"](image, ids, "dark", 2)

    def test_pointer_and_build_logs_cannot_be_inferred_from_pixels(self):
        source = ROOT/"linux/light/x11-1"
        for name, extra in [("built.txt", "initial v 800"), ("hits.txt", "hg 800")]:
            with TemporaryDirectory() as directory:
                folder = Path(directory)
                for file in source.iterdir():
                    if file.name == name:
                        (folder/name).write_text(file.read_text()+extra+"\n")
                    else:
                        (folder/file.name).symlink_to(file)
                with self.assertRaises(AssertionError):
                    study["inspect"](folder, 1, "light")

    def test_wheel_cannot_scroll_the_neighbor(self):
        image = study["read"](ROOT/"light/swiftui/wheel.png", 2)
        ids, _ = study["expected"]("wheel")
        image[72:584, 48:128] = image[72:584, 168:248]
        with self.assertRaises(AssertionError):
            study["check_pixels"](image, ids, "light", 2)
