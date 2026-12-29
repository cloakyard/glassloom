"""Guard against regressions hidden by a passing accessibility or pixel trace alone."""

import json
import runpy
import shutil
import tempfile
import unittest
from pathlib import Path

from PIL import Image

study = runpy.run_path(str(Path(__file__).with_name("verify-form-guests.py")))
guests = study["MAC"]["ARCHIVE"].parent / "guests"


class GuestFormTests(unittest.TestCase):
    def fixture(self, guest):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        shutil.copytree(guests / guest, root, dirs_exist_ok=True)
        return root

    def damage(self, guest, mode, step, mutate):
        root = self.fixture(guest)
        path = root / mode / "states.json"
        states = json.loads(path.read_text())
        mutate(next(s for s in states if s["step"] == step))
        path.write_text(json.dumps(states))
        with self.assertRaisesRegex(AssertionError, f"{mode}/{step}.png"):
            study["grade"](root)

    def test_missed_nested_hit(self):
        self.damage(
            "windows", "boxes", "rtl-nested", lambda r: r["status"]["hits"].pop()
        )

    def test_label_loses_focus_to_panel(self):
        def blur(row):
            for peer in row["peers"]:
                peer["focused"] = False

        self.damage("ubuntu", "de", "focus-stacked", blur)

    def test_wrong_accessible_name(self):
        def mislabel(row):
            next(p for p in row["peers"] if p["role"] == "Edit")["name"] = "City"

        self.damage("windows", "fields", "tab", mislabel)

    def test_pane_does_not_resize(self):
        self.damage(
            "windows", "ar", "restored", lambda r: r["status"].update(width=264)
        )

    def test_undo_does_not_update_peer(self):
        def undo(row):
            next(p for p in row["peers"] if p["focused"])["value"] = "Park"

        self.damage("ubuntu", "en", "undo", undo)

    def test_stale_paint(self):
        for guest, mode, source, step in (
            ("windows", "boxes", "compact", "rtl"),
            ("ubuntu", "de", "0", "focus"),
            ("windows", "en", "focus", "edit"),
            ("ubuntu", "ar", "edit-stacked", "undo"),
        ):
            with self.subTest(guest=guest, step=step):
                root = self.fixture(guest)
                shutil.copyfile(
                    root / mode / f"{source}.png", root / mode / f"{step}.png"
                )
                with self.assertRaisesRegex(AssertionError, f"{mode}/{step}.png"):
                    study["grade"](root)

    def test_unexpected_tint_is_not_excluded_from_neutral_comparison(self):
        root = self.fixture("windows")
        file = root / "boxes/wide.png"
        with Image.open(file) as original:
            image = original.convert("RGB")
        image.paste((241, 241, 243), (220, 80, 231, 86))
        image.save(file)
        with self.assertRaisesRegex(AssertionError, "unexpected group tint"):
            study["grade"](root)
