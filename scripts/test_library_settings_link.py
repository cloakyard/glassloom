"""Reject false positives in external Settings activation and native readback."""
from copy import deepcopy
from pathlib import Path
import runpy
import tempfile
import unittest

from PIL import Image

study = runpy.run_path(str(Path(__file__).with_name("verify-library-settings-link.py")))
ROOT = study["ARCHIVE"] / "mac/light"
SOURCE = ROOT / "gpui"


class SettingsLinkTests(unittest.TestCase):
    def test_rejects_missing_reuse_lost_focus_and_invalid_tree(self):
        original = study["read"](SOURCE / "observations.json")
        for state, field, invalid in (
            ("owner", "windows", 1), ("linked", "windows", 3),
            ("reused", "window", -1), ("reused", "entry", "Home"),
            ("returned", "focusedRole", "AXTextField"), ("guard", "entry", "pz"),
            ("reopened", "window", original["states"][0]["window"]), ("closed", "windows", 2),
            ("filtered", "link", {"role": "AXButton", "enabled": False}),
        ):
            with self.subTest(state=state, field=field), self.assertRaises(ValueError):
                modified = deepcopy(original)
                next(r for r in modified["states"] if r["state"] == state)[field] = invalid
                study["measure"](modified, SOURCE, "gpui", "light")

    def test_stale_presentation_with_correct_accessibility_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            for path in SOURCE.glob("*.png"):
                (Path(tmp) / path.name).symlink_to(SOURCE / "linked.png" if path.stem == "edited" else path)
            with self.assertRaisesRegex(ValueError, "stale profile pixels"):
                study["measure"](study["read"](SOURCE / "observations.json"), Path(tmp), "gpui", "light")

    def test_label_is_also_visible_in_the_recorded_frame(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = study["read"](SOURCE / "observations.json")
            with Image.open(SOURCE / "filtered.png") as frame:
                Image.new("RGB", frame.size, "white").save(Path(tmp) / "filtered.png")
            with self.assertRaisesRegex(ValueError, "missing label ink"):
                study["measure"](report, Path(tmp), "gpui", "light")

    def test_rejects_the_previous_stretched_button(self):
        results = study["read"](ROOT.parent / "results.json")
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for path in SOURCE.glob("*.png"):
                (folder / path.name).symlink_to(path)
            (folder / "observations.json").symlink_to(study["ARCHIVE"] / "before/light/observations.json")
            with self.assertRaisesRegex(ValueError, "link bounds"):
                study["compare"](folder, "gpui", "light", results["light"]["swiftui"])


if __name__ == "__main__":
    unittest.main()
