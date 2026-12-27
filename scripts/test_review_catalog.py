import json
from pathlib import Path
import runpy
from PIL import Image
import tempfile
import unittest

import audit_interactions as audit


add_screenshots = runpy.run_path(str(audit.ROOT / "scripts/review-catalog.py"))["add_screenshots"]


class ReviewCatalogTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.path = self.root / "interactions.json"
        self.manifest = self.root / "screenshots.json"
        self.name = "testPanels Expanded sheet.png"
        self.image = self.root / "light" / self.name
        self.image.parent.mkdir()
        Image.new("RGB", (1206, 2622)).save(self.image)
        self.manifest.write_text(json.dumps({"light": [self.name], "dark": []}))
        page, targets = runpy.run_path(str(audit.ROOT / "scripts/compare-catalog"))["TESTS"]["testPanels"]
        info = dict(platform="iOS", page=page, os="Version 27.3", appearance="light",
                    width=402, height=874, scale=3)
        mode = dict(conditions={"testPanels": info}, tests={"testPanels": "Passed"})
        self.report = dict(device="iPhone-17", input="XCTest simulated touch and typing",
                           modes={"light": mode}, plan={"testPanels": dict(page=page, targets=targets)})

    def read(self):
        self.path.write_text(json.dumps(self.report))
        run = dict(model="iPhone 17", platform="iOS")
        add_screenshots(self.path, [run], audit.catalog_results([self.path]), self.root / "index.html")
        return run.get("states", {}).get("testPanels", {})

    def test_only_listed_attachments_of_matching_passes_are_shown(self):
        (self.image.parent / "testPanels Older run.png").write_bytes(self.image.read_bytes())
        states = self.read()
        self.assertEqual(list(states), ["Expanded sheet"])
        self.assertEqual(list(states["Expanded sheet"]), ["light"])
        self.assertEqual(states["Expanded sheet"]["light"]["src"], "light/testPanels%20Expanded%20sheet.png")
        self.report["modes"]["light"]["conditions"]["testPanels"]["appearance"] = "dark"
        self.assertEqual(self.read(), {})
        self.manifest.unlink()
        self.assertEqual(self.read(), {})

    def test_empty_screen_warns_but_keeps_the_original_available(self):
        state = self.read()["Expanded sheet"]["light"]
        self.assertTrue(state["lowContrast"])
        self.assertIn("src", state)
        image = Image.new("RGB", (1206, 2622))
        image.paste("white", (0, 0, 1206, 90))
        image.save(self.image)
        self.assertTrue(self.read()["Expanded sheet"]["light"]["lowContrast"])
        image.paste("white", (100, 700, 640, 900))
        image.save(self.image)
        self.assertFalse(self.read()["Expanded sheet"]["light"]["lowContrast"])

    def test_missing_or_mismatched_pixels_are_unavailable(self):
        self.image.write_bytes(b"truncated")
        self.assertIn("error", self.read()["Expanded sheet"]["light"])
        self.image.unlink()
        self.assertIn("error", self.read()["Expanded sheet"]["light"])

    def test_paths_and_duplicates_are_rejected(self):
        for names in ([self.name, self.name], ["testPanels ../other.png"], ["testUnknown Sheet.png"]):
            self.manifest.write_text(json.dumps({"light": names}))
            with self.assertRaises(ValueError):
                self.read()

    def test_reject_an_attachment_from_a_different_appearance_run(self):
        self.manifest.write_text(json.dumps({"dark": [self.name]}))
        with self.assertRaisesRegex(ValueError, "Missing dark launch receipt"):
            self.read()

    def test_recheck_keeps_both_captures_with_the_same_title(self):
        self.path.write_text(json.dumps(self.report))
        run = dict(model="iPhone 17", platform="iOS")
        records = audit.catalog_results([self.path])
        add_screenshots(self.path, [run], records, self.root / "index.html")
        add_screenshots(self.path, [run], records, self.root / "index.html", group="Recheck 1")
        self.assertEqual(run["states"], run["Recheck 1"])
        self.assertIsNot(run["states"], run["Recheck 1"])


if __name__ == "__main__":
    unittest.main()
