"""Check the Windows capture retry decision using damaged DWM captures."""
import json
from pathlib import Path
import runpy
import shutil
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
readback = runpy.run_path(str(ROOT / "ports/windows/window_pixels.py"))
missing_band = readback["missing_client_band"]
frame_ready = readback["frame_ready"]
surface = runpy.run_path(str(ROOT / "ports/windows/verify-surface.py"))["measure"]


class SurfaceReadback(unittest.TestCase):
    recorded = ROOT / "evidence/windows/surface"

    def test_remote_software_adapter_does_not_count_as_hardware(self):
        # The recorded GpuSpecs flag alone says this is a hardware GPU.
        with self.assertRaisesRegex(ValueError, "Microsoft Basic Render Driver"):
            surface(self.recorded, require_hardware=True)

    def test_virtio_can_verify_the_vm_without_claiming_a_physical_adapter(self):
        guest = ROOT / "evidence/windows/arm64/desktop/surface"
        self.assertEqual(surface(guest), json.loads((guest / "results.json").read_text()))
        with self.assertRaisesRegex(ValueError, "VirtIO"):
            surface(guest, require_hardware=True)

    def test_fractional_bounds_and_resize_spill(self):
        # Exercise the grader with synthetic DPI variants of the same readback.
        # Window resize deltas stay in device pixels at every scale.
        for dpi in (120, 144, 168, 192):
            with self.subTest(dpi=dpi), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp) / "surface"
                shutil.copytree(self.recorded, root)
                scale = dpi / 96
                for variant in ("glass", "opaque"):
                    folder = root / variant
                    path = folder / "observations.json"
                    data = json.loads(path.read_text())
                    for row in data["states"]:
                        large = row["state"] == "larger"
                        size = [int(370 * scale) + 80 * large, int(180 * scale) + 40 * large]
                        row.update(dpi=dpi, size=size)
                        frame = folder / (row["state"] + ".png")
                        with Image.open(frame) as im:
                            pixels = np.asarray(im.convert("RGB"))
                        y, x = np.ogrid[:size[1], :size[0]]
                        sample = pixels[((y+.5)/scale).astype(int), ((x+.5)/scale).astype(int)]
                        Image.fromarray(sample).save(frame)
                    path.write_text(json.dumps(data))
                self.assertEqual(surface(root)["dpi"], dpi)
                frame = root / "glass/larger.png"
                with Image.open(frame) as im:
                    im.putpixel((im.width - 2, im.height - 2), (0, 0, 0))
                    im.save(frame)
                with self.assertRaisesRegex(AssertionError, "escaped.*larger"):
                    surface(root)


class ScrollReadback(unittest.TestCase):
    def test_scroll_profile_retries_the_missing_tail_before_grading(self):
        # Run 52682745719 lost x=246..519 of row 11. The regular scanline
        # gate permits edge rules of this length in other windows.
        with patch.object(sys, "path", [str(ROOT / "ports/windows"), *sys.path]):
            from desktop import BACKGROUNDS
        colors = BACKGROUNDS["Glass scroll views"]
        root = ROOT / "evidence/interaction/scroll-glass/windows"
        with Image.open(root / "readback/inner-overrun-incomplete.png") as image:
            broken = image.convert("RGB")
        self.assertFalse(missing_band(broken))
        self.assertFalse(frame_ready(broken, colors, multicolor=True))
        for page in ("vertical", "horizontal"):
            for theme in ("light", "dark"):
                frames = list((root / page / theme).glob("*.png"))
                self.assertEqual(len(frames), 18)
                for path in frames:
                    with self.subTest(page=page, theme=theme, stage=path.stem), Image.open(path) as image:
                        self.assertTrue(frame_ready(image.convert("RGB"), colors, multicolor=True))
        with Image.open(root / "vertical/dark/inner-overrun.png") as image:
            clipped = image.convert("RGB")
        clipped.paste((0, 0, 0), (0, 0, 4, 4))
        self.assertTrue(frame_ready(clipped, colors, multicolor=True))


class PartialScanline(unittest.TestCase):
    def test_single_partial_scanline_retries_even_with_a_matching_witness(self):
        # Run 52489807409 lost x=64..703 of row 15 on Daybreak's return trip.
        sky, ground = (54, 67, 104), (242, 244, 245)
        complete = Image.new("RGB", (704, 484), sky)
        complete.paste(ground, (0, 304, 704, 484))
        witness = [((8, 308), ground)]
        for start in (0, 64):
            with self.subTest(start=start):
                damaged = complete.copy()
                damaged.paste((0, 0, 0), (start, 15, start + 640, 16))
                self.assertFalse(frame_ready(damaged, [], witness))
                self.assertFalse(frame_ready(damaged, [sky]))
        self.assertTrue(frame_ready(complete, [], witness))

    def test_partial_black_bars_and_interior_rules_are_real_content(self):
        image = Image.new("RGB", (640, 280), "white")
        # Resizing the adaptive toolbar can leave a black strip along the
        # bottom. Also allow a bar inside the frame and a short edge rule.
        for bounds in ((0, 277, 553, 280), (32, 80, 608, 81), (0, 160, 360, 161)):
            image.paste((0, 0, 0), bounds)
        self.assertFalse(missing_band(image))


class MaterialMotionReadback(unittest.TestCase):
    def test_wait_for_two_complete_matching_rows_and_allow_black_masks(self):
        with patch.object(sys, "path", [str(ROOT / "ports/windows"), *sys.path]):
            import material_motion

        user, app = Mock(), Mock()
        rect = material_motion.wintypes.RECT(0, 0, 1600, 320)
        app.poll.return_value = None
        for n, color in [(65535, "black"), (65534, "white"), (128, "gray")]:
            frame = Image.new("RGB", (1600, 320), color)
            for i in range(16):
                for row in (4, 164):
                    frame.putpixel((4 + 8 * i, row), (255 if n & (1 << i) else 0,) * 3)
            stale = frame.copy()
            stale.putpixel((4, 164), (0 if n & 1 else 255,) * 3)
            reads = [stale, stale]
            if n == 128:
                damaged = frame.copy()
                damaged.paste((0, 0, 0), (0, 230, 1600, 231))
                reads.extend([damaged, damaged])
            reads.extend([frame, frame])
            with (self.subTest(n=n), patch.object(material_motion.wintypes, "RECT", return_value=rect),
                  patch.object(material_motion, "client_image", side_effect=reads) as grab):
                self.assertEqual(material_motion.presented(user, app, 1, ROOT, n), frame.tobytes())
                self.assertEqual(grab.call_count, len(reads))


class SearchReadback(unittest.TestCase):
    def test_shared_search_scene_passes_the_windows_capture_gate(self):
        # Run 52535375769 rejected the repainted dark scene before saving
        # its first frame. Use the shared example's Metal captures to
        # exercise its fill independently of DWM and the Windows runner.
        with patch.object(sys, "path", [str(ROOT / "ports/windows"), *sys.path]):
            from desktop import BACKGROUNDS
        colors = BACKGROUNDS["Glass search"]
        folder = ROOT / "evidence/verification/search-comparison/mac"
        for theme in ("light", "dark"):
            for step in ("plain-initial", "plain-focus"):
                with self.subTest(theme=theme, step=step), Image.open(folder/theme/(step+".png")) as image:
                    self.assertTrue(frame_ready(image.convert("RGB"), colors))
        self.assertFalse(frame_ready(Image.new("RGB", (600, 448), (32, 32, 32)), colors))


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
