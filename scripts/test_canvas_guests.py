"""Show that the guest drawing replay catches independent state and paint failures."""
import json
from pathlib import Path
import runpy
import shutil
import tempfile
import unittest

from PIL import Image

replay = runpy.run_path(str(Path(__file__).with_name("verify-canvas-guests.py")))
archive = Path(__file__).resolve().parents[1] / "evidence/verification/canvas/guests"


class GuestCanvasTests(unittest.TestCase):
    def fixture(self, guest):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return shutil.copytree(archive / guest, Path(tmp.name) / "study")

    def damage(self, guest, case, step, change):
        root = self.fixture(guest)
        path = root / case / "states.json"
        rows = replay["read"](path)
        change(next(r for r in rows if r["step"] == step))
        path.write_text(json.dumps(rows))
        with self.assertRaisesRegex(AssertionError, step):
            replay["grade"](root)

    def test_original_four_sample_stroke_misses_the_native_grid_limit(self):
        root = self.fixture("windows")
        for state in ("standard", "restored"):
            for image in (root / "contours").glob(state + "*.png"):
                shutil.copyfile(archive / "before/windows.png", image)
        with self.assertRaisesRegex(AssertionError, "stroke"):
            replay["grade"](root)

    def test_flipped_contour_missed(self):
        def miss(row):
            row["status"]["hit"] = -1

        self.damage("windows", "paths", "flipped", miss)

    def test_invoke_not_dispatched(self):
        def stale(row):
            row["status"]["index"] = 1

        self.damage("ubuntu", "paths", "reverse", stale)

    def test_keyboard_focus_missing(self):
        def blur(row):
            next(p for p in row["peers"] if p["name"] == "Next")["focused"] = False

        self.damage("windows", "paths", "tab", blur)

    def test_winding_hole_still_filled(self):
        def stale(row):
            row["status"]["hits"][-1] = "winding-inside"

        self.damage("ubuntu", "contours", "reversed-104", stale)

    def test_pointer_evidence_out_of_order(self):
        def swap(row):
            row["status"]["hits"].reverse()

        self.damage("windows", "contours", "standard-56", swap)

    def test_stale_drawing_layers(self):
        for guest, step, previous, box in [
            ("windows", "top", "hit", (24, 192, 344, 328)),
            ("ubuntu", "next", "tab", (376, 192, 536, 328)),
            ("windows", "next", "tab", (24, 40, 536, 168)),
            ("ubuntu", "tab", "sheared", (0, 0, 560, 38)),
        ]:
            with self.subTest(guest=guest, step=step, box=box):
                root = self.fixture(guest)
                path = root / "paths" / f"{step}.png"
                with Image.open(path) as image, Image.open(path.with_name(f"{previous}.png")) as old:
                    modified = image.copy()
                    modified.paste(old.crop(box), box)
                modified.save(path)
                with self.assertRaisesRegex(AssertionError, step):
                    replay["grade"](root)
