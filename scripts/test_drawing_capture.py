"""Windows bitmap captures must wait for the intended layout after a key press."""
from pathlib import Path
import runpy
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
capture = runpy.run_path(str(ROOT / "ports/windows/drawing.py"))


class DrawingCaptureTests(unittest.TestCase):
    def test_previous_bitmap_cannot_satisfy_next_layout(self):
        for theme in ("light", "dark"):
            folder = ROOT / "evidence/interaction/images/windows" / theme
            previous = None
            for stage in capture["STUDIES"]["images"]:
                samples = capture["witnesses"]("images", stage, theme == "dark")

                def matches(frame):
                    return all(max(abs(a-b) for a, b in zip(frame.getpixel(pos), rgb)) <= 2
                               for pos, rgb in samples)

                with Image.open(folder / f"{stage}.png") as image:
                    self.assertTrue(matches(image), (theme, stage))
                    if previous is not None:
                        self.assertFalse(matches(previous), (theme, stage))
                    previous = image.copy()
