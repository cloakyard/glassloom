"""Protect the original SwiftUI thresholds and the five other 4 pt strokes."""

import json
import runpy
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

study = runpy.run_path(str(Path(__file__).with_name("verify-ellipse-stroke.py")))
archive = study["ARCHIVE"]
shapes = study["shapes"]


class EllipseStroke(unittest.TestCase):
    def replay(self, root):
        folder = root / "strokes"
        folder.mkdir()
        for palette, last in study["REPEATS"].items():
            data = (archive / f"shapes-{palette}/border.png").read_bytes()
            for step in (palette, last):
                (folder / f"{step}.png").write_bytes(data)
        (root / "host.json").write_text(json.dumps({"dpi": 96}))
        states = [{"step": step, "status": {"window": 123, "windows": 1, "title": "Glass shapes"}}
                  for step in ("light", "dark", "return", "repeat")]
        (folder / "states.json").write_text(json.dumps(states))

    def test_four_step_capture_checks_both_full_client_returns(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.replay(root)
            result = study["recheck"](root, root)
            self.assertEqual(result["baseline"], result["candidate"])
            self.assertTrue(result["candidate"]["single_window"])
            self.assertTrue(result["candidate"]["exact_client_return"])
            self.assertFalse(result["passed"])
            for step in ("return", "repeat"):
                with self.subTest(step=step):
                    path = root / f"strokes/{step}.png"
                    original = path.read_bytes()
                    with Image.open(path) as image:
                        damaged = image.convert("RGB")
                    damaged.putpixel((0, 351), (0, 0, 0))
                    damaged.save(path)
                    with self.assertRaisesRegex(AssertionError, "restore"):
                        study["recheck"](archive, root)
                    path.write_bytes(original)

    def test_metadata_rejects_wrong_dpi_and_changed_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.replay(root)
            host = root / "host.json"
            host.write_text(json.dumps({"dpi": 120}))
            with self.assertRaisesRegex(AssertionError, "host.json"):
                study["describe"](root)
            host.write_text(json.dumps({"dpi": 96}))
            path = root / "strokes/states.json"
            states = json.loads(path.read_text())
            states[-1]["status"]["window"] += 1
            path.write_text(json.dumps(states))
            with self.assertRaisesRegex(AssertionError, "states.json"):
                study["describe"](root)

    def test_archived_scores_reproduce_the_dark_miss_without_an_allowance(self):
        report = study["recheck"](archive, archive)
        self.assertFalse(report["passed"])
        for palette, result in report["palettes"].items():
            record = json.loads((archive / f"shapes-{palette}/results.json").read_text())
            self.assertEqual(result["baseline"], result["candidate"])
            self.assertFalse(any(result["changed_pixels"].values()))
            scores = result["candidate"]["scores"]
            self.assertEqual(len(scores), 6)
            for name, score in scores.items():
                self.assertEqual(score, record["states"]["border"][name])
            self.assertEqual(result["candidate"]["passed"], palette == "light")
        self.assertEqual(report["palettes"]["dark"]["candidate"]["misses"], {
            "border/ellipse": {"measured": .888129, "target_at_least": .888928}
        })

    def test_mislabelled_palette_is_rejected(self):
        image = shapes.read(archive / "shapes-light/border.png", 1)
        with self.assertRaises(AssertionError):
            shapes.tiles(image, "dark", "border")

    def test_filled_ellipse_is_rejected(self):
        image = shapes.read(archive / "shapes-light/border.png", 1)
        image[328, 520] = [255, 64, 64]
        with self.assertRaisesRegex(AssertionError, "ellipse.*center"):
            shapes.tiles(image, "light", "border")

    def test_shifted_ellipse_or_neighbor_fails_independently(self):
        native = shapes.tiles(shapes.read(shapes.REFERENCE / "light/swiftui/border.png", 2),
                              "light", "border")
        for name in ("ellipse", "capsule"):
            with self.subTest(name=name):
                current = study["borders"](archive, "light")
                tile, mask = current[name]
                current[name] = tile, np.roll(mask, 2, axis=1)
                report = study["measure"](native, current)
                self.assertFalse(report["passed"])
                self.assertEqual(set(report["misses"]), {f"border/{name}"})


if __name__ == "__main__":
    unittest.main()
