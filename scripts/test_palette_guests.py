"""Keep guest swatches, accessibility trees and host edits in agreement."""

import json
import runpy
import shutil
import tempfile
import unittest
from pathlib import Path

from PIL import Image

study = runpy.run_path(str(Path(__file__).with_name("verify-palette-guests.py")))
guests = study["MAC"]["ARCHIVE"].parent / "guests"


class GuestPaletteTests(unittest.TestCase):
    def fixture(self, guest):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        shutil.copytree(guests / guest, root, dirs_exist_ok=True)
        return root

    def change(self, guest, step, mutate):
        folder = self.fixture(guest)
        path = folder / "palette/states.json"
        rows = json.loads(path.read_text())
        mutate(next(row for row in rows if row["step"] == step))
        path.write_text(json.dumps(rows))
        with self.assertRaisesRegex(AssertionError, f"/palette/{step}.png"):
            study["grade"](folder)

    def test_restore_ignores_host_replacement(self):
        self.change(
            "windows",
            "host-cancel",
            lambda r: r["status"].update(selection=[34, 126, 146, 255]),
        )

    def test_rgb_edit_discards_alpha(self):
        self.change(
            "ubuntu",
            "accept-ax",
            lambda r: r["status"].update(preview=[255, 80, 50, 255]),
        )

    def test_outside_click_also_resets(self):
        self.change("windows", "outside", lambda r: r["status"].update(resets=1))

    def test_accessible_slider_did_not_follow_keyboard(self):
        def damage(row):
            next(p for p in row["peers"] if p["name"] == "Red")["value"] = 34

        self.change("windows", "red", damage)

    def test_failed_focus_restore(self):
        def blur(row):
            for peer in row["peers"]:
                peer["focused"] = False

        self.change("ubuntu", "cancel-button", blur)

    def test_lost_popover_attachment(self):
        root = self.fixture("windows")
        path = root / "palette/below.png"
        with Image.open(path) as original:
            image = original.convert("RGB")
        image.paste((242, 243, 245), (360, 108, 400, 121))
        image.save(path)
        with self.assertRaisesRegex(AssertionError, "missing attachment"):
            study["grade"](root)

    def test_stale_pixels_with_correct_model(self):
        for guest, step, source in [
            ("ubuntu", "moved", "below"),
            ("windows", "half", "clear"),
            ("ubuntu", "adjust", "host"),
            ("windows", "tab-green", "tab-blue"),
        ]:
            with self.subTest(step=step):
                root = self.fixture(guest)
                shutil.copyfile(
                    root / "palette" / f"{source}.png", root / "palette" / f"{step}.png"
                )
                with self.assertRaisesRegex(AssertionError, f"/palette/{step}.png"):
                    study["grade"](root)
