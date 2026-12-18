"""Check the Windows capture retry decision using damaged DWM captures."""
from pathlib import Path
import runpy
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
readback = runpy.run_path(str(ROOT / "ports/windows/window_pixels.py"))
missing_band = readback["missing_client_band"]
frame_ready = readback["frame_ready"]


class WindowReadback(unittest.TestCase):
    def test_incomplete_expansion_retries_without_rejecting_the_restored_sidebar(self):
        # Run 49084518134 lost row 13 and part of row 12 across the selected tab.
        folder = ROOT / "evidence/interaction/navigation/windows"
        with Image.open(folder/"readback/expanded-incomplete.png") as damaged:
            self.assertTrue(missing_band(damaged.convert("RGB")))
        for theme in ("light", "dark"):
            with Image.open(folder/theme/"expanded.png") as restored:
                self.assertFalse(missing_band(restored.convert("RGB")))

    def test_partial_settings_frame_cannot_pass_on_its_white_background(self):
        # Run 49745865200 lost the Profile field above an intact bottom half.
        folder = ROOT / "evidence/interaction/library-settings-return/windows"
        white = (255, 255, 255)
        for file, ready in [("readback/settings-incomplete.png", False), ("light/settings.png", True)]:
            with self.subTest(file=file), Image.open(folder/file) as image:
                frame = image.convert("RGB")
                # Both samples alone would have accepted the damaged capture.
                witness = [((12, frame.height - 12), white)]
                self.assertEqual(frame.getpixel(witness[0][0]), white)
                self.assertEqual(frame_ready(frame, [white]), ready)
                self.assertEqual(frame_ready(frame, [], witness), ready)
