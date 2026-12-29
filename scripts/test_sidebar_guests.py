"""Reject stale guest sidebar state even if the other two observation paths agree."""

import json
import runpy
import shutil
import tempfile
import unittest
from pathlib import Path

from PIL import Image

study = runpy.run_path(str(Path(__file__).with_name("verify-sidebar-guests.py")))
archive = study["ARCHIVE"]


class GuestSidebarTests(unittest.TestCase):
    def fixture(self, guest):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        shutil.copytree(archive / guest, root, dirs_exist_ok=True)
        return root

    def damage(self, guest, step, change, *, mode="sidebar"):
        root = self.fixture(guest)
        path = root / mode / "states.json"
        frames = study["read"](path)
        change(next(frame for frame in frames if frame["step"] == step))
        path.write_text(json.dumps(frames))
        with self.assertRaisesRegex(AssertionError, f"{mode}/{step}.png"):
            study["grade"](root)

    def damage_peer(self, guest, step, name, field, value, **kwargs):
        def change(frame):
            peer = next(p for p in frame["peers"] if p["name"] == name)
            peer[field] = value

        self.damage(guest, step, change, **kwargs)

    def test_bound_selection_lost_when_hidden(self):
        def lose_selection(frame):
            frame["status"]["selection"] = 6

        self.damage("windows", "ax-hide", lose_selection)

    def test_hidden_branch_was_reset(self):
        def close_design(frame):
            frame["status"]["expanded"][-1] = False

        self.damage("ubuntu", "folded", close_design)

    def test_reversed_favorites_changed_selected_identity(self):
        self.damage_peer("windows", "reverse", "Shared", "selected", False)

    def test_wrong_focus_after_accessible_press(self):
        self.damage_peer("ubuntu", "ax-select", "Icons", "focused", False)

    def test_badge_description_lags_paint(self):
        self.damage_peer("windows", "zero", "Inbox", "description", "12")
        self.damage_peer("ubuntu", "large", "Inbox", "description", "")
        self.damage_peer("windows", "restore", "Inbox", "description", "999")

    def test_disclosure_caption_lags_state(self):
        self.damage_peer("windows", "reveal", "Collapse Local", "name", "Expand Local")
        self.damage_peer("ubuntu", "exit", "Expand Local", "name", "Collapse Local")

    def test_exposed_expansion_property_disagrees_with_caption(self):
        self.damage_peer("windows", "expanded", "Local", "expanded", False)

    def test_disclosure_not_operable(self):
        self.damage_peer("windows", "previous", "Expand Design", "enabled", False)

    def test_screen_reader_receives_unclipped_item(self):
        self.damage_peer(
            "windows",
            "projects",
            "Inbox",
            "bounds",
            [10, -19, 228, 32],
            mode="sidebar-scroll",
        )

    def test_stale_atspi_offset(self):
        self.damage_peer(
            "ubuntu",
            "projects",
            "Inbox",
            "bounds",
            [10, 0, 228, 32],
            mode="sidebar-scroll",
        )

    def test_old_paint_survives_a_correct_binding_and_tree(self):
        for guest, step, stale in [
            ("windows", "zero", "previous"),
            ("ubuntu", "large", "restore"),
            ("ubuntu", "ax-hide", "ax-select"),
            ("windows", "reverse", "limit"),
            ("ubuntu", "reveal", "back"),
            ("windows", "release", "exit"),
        ]:
            with self.subTest(guest=guest, step=step):
                root = self.fixture(guest)
                folder = root / "sidebar"
                shutil.copyfile(folder / (stale + ".png"), folder / (step + ".png"))
                with self.assertRaisesRegex(AssertionError, f"sidebar/{step}.png"):
                    study["grade"](root)

    def test_scroll_offset_changes_without_peer_movement(self):
        root = self.fixture("ubuntu")
        folder = root / "sidebar-scroll"
        shutil.copyfile(folder / "archive.png", folder / "previous.png")
        with self.assertRaisesRegex(AssertionError, "sidebar-scroll/previous.png"):
            study["grade"](root)

    def test_wrong_three_digit_count(self):
        root = self.fixture("windows")
        path = root / "sidebar/large.png"
        with Image.open(path) as image, Image.open(path.with_name("inserted.png")) as wrong:
            region = (195, 38, 234, 58)
            image.paste(wrong.crop(region), region)
            image.save(path)
        with self.assertRaisesRegex(AssertionError, "sidebar/large.png"):
            study["grade"](root)

    def test_original_ubuntu_badges_fail_the_ink_check(self):
        self.assertEqual(
            study["read"](archive / "before/host.json"),
            study["read"](archive / "ubuntu/host.json"),
        )
        rows = study["read"](archive / "before/states.json")
        recorded = {f["step"]: f for f in rows}
        for step, row, original in (
            ("initial", 1, 3.877),
            ("saved", 1, 3.330),
            ("expanded", 4, 2.963),
            ("recent", 4, 3.788),
            ("large", 1, 3.407),
        ):
            with self.subTest(step=step):
                frame = study["SIDE"]["read"](archive / "before" / f"{step}.png", 1)
                state = study["expected"]("sidebar", step)
                self.assertEqual(recorded[step]["status"], state)
                study["check_tree"](recorded[step], state, windows=False, height=352, offset=0)
                ratios = dict(study["badge_contrasts"](frame, state))
                self.assertEqual(round(ratios[row], 3), original)
                with self.assertRaisesRegex(AssertionError, "low badge contrast"):
                    study["check_badges"](frame, state, {})

    def test_badge_can_be_visible_but_too_faint(self):
        root = self.fixture("windows")
        path = root / "sidebar/saved.png"
        with Image.open(path) as image:
            region = (195, 38, 234, 58)
            fill = Image.new(image.mode, (39, 20), image.getpixel((170, 48)))
            image.paste(Image.blend(image.crop(region), fill, 0.25), region)
            image.save(path)
        with self.assertRaisesRegex(AssertionError, "low badge contrast"):
            study["grade"](root)

    def test_unrelated_pixels_changed_with_the_count(self):
        root = self.fixture("windows")
        path = root / "sidebar/zero.png"
        with Image.open(path) as image:
            image.putpixel((140, 54), image.getpixel((170, 208)))
            image.save(path)
        with self.assertRaisesRegex(AssertionError, "outside badge"):
            study["grade"](root)

    def test_old_chevron_only(self):
        root = self.fixture("windows")
        path = root / "sidebar/ax-open.png"
        with Image.open(path) as image, Image.open(path.with_name("restore.png")) as closed:
            region = (23, 198, 37, 218)
            image.paste(closed.crop(region), region)
            image.save(path)
        with self.assertRaisesRegex(AssertionError, "sidebar/ax-open.png"):
            study["grade"](root)
