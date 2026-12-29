"""Reject stale Field Notes commands, accessible rows and independently stale paint."""

import json
import runpy
import shutil
import tempfile
import unittest
from pathlib import Path

from PIL import Image

study = runpy.run_path(str(Path(__file__).with_name("verify-command-guests.py")))
guests = study["MAC"]["ARCHIVE"].parent / "guests"


class GuestCommandsTests(unittest.TestCase):
    def fixture(self, guest):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        shutil.copytree(guests / guest, root, dirs_exist_ok=True)
        return root

    def damage(self, guest, step, mutate):
        root = self.fixture(guest)
        path = root / "notebook/states.json"
        frames = study["read"](path)
        mutate(next(f for f in frames if f["step"] == step))
        path.write_text(json.dumps(frames))
        with self.assertRaisesRegex(AssertionError, f"notebook/{step}.png"):
            study["grade"](root)

    def test_windows_invoke_closed_the_menu_before_archiving(self):
        root = self.fixture("windows")
        path = root / "notebook/states.json"
        before = guests / "before"
        # Replay the original failing invocation with its own pixels and peers.
        frames = study["read"](path)
        failed = next(f for f in study["read"](before / "states.json") if f["step"] == "activate")
        frames = [failed if f["step"] == "activate" else f for f in frames]
        path.write_text(json.dumps(frames))
        shutil.copyfile(before / "activate.png", path.with_name("activate.png"))
        with self.assertRaisesRegex(AssertionError, "notebook/activate.png"):
            study["grade"](root)

    def test_disabled_shortcut_took_effect(self):
        def run(frame):
            status = frame["status"]
            status["archive"].append(status["text"])

        self.damage("windows", "disabled-again", run)

    def test_archive_copied_previous_note(self):
        def stale(frame):
            notes = frame["status"]["archive"]
            notes[-1] = notes[0]

        self.damage("ubuntu", "send", stale)

    def test_snapshot_kept_old_location(self):
        def stale(frame):
            frame["status"]["snapshot"][1] = "Lake"

        self.damage("windows", "snapshot", stale)

    def test_wrong_caption_or_command(self):
        for guest, step, before, after in [
            ("windows", "return-menu", "Show Sidebar", "Hide Sidebar"),
            ("ubuntu", "reopen", "Unpin Note", "Pin Note"),
            ("windows", "file", "Save Snapshot", "Print…"),
        ]:
            with self.subTest(step=step):

                def rename(frame, old=before, new=after):
                    next(p for p in frame["peers"] if p["name"] == old)["name"] = new

                self.damage(guest, step, rename)

    def test_archive_reenabled_early(self):
        def enable(frame):
            next(p for p in frame["peers"] if p["name"] == "Archive Copy")[
                "enabled"
            ] = True

        self.damage("ubuntu", "skip", enable)

    def test_wrong_editor_after_sidebar_returns(self):
        def redirect(frame):
            for peer in frame["peers"]:
                peer["focused"] = peer["name"] == "Title"

        self.damage("windows", "restore", redirect)

    def test_stale_editor_bounds_after_sidebar_hides(self):
        def offset(frame):
            field = next(p for p in frame["peers"] if p["role"] == "entry")
            field["bounds"][0] += 175

        self.damage("ubuntu", "hide", offset)

    def test_missing_divider(self):
        root = self.fixture("ubuntu")
        path = root / "notebook/file.png"
        with Image.open(path) as source:
            image = source.copy()
        image.paste(image.crop((0, 76, 800, 77)), (0, 77))
        image.save(path)
        with self.assertRaisesRegex(AssertionError, "missing divider"):
            study["grade"](root)

    def test_correct_peers_with_stale_pixels(self):
        for guest, step, old in [
            ("windows", "first", "notebook"),
            ("ubuntu", "reopen", "notebook"),
            ("ubuntu", "draft", "file"),
            ("windows", "hide", "again"),
            ("ubuntu", "activate", "pin"),
            ("windows", "title", "show"),
            ("ubuntu", "next", "title"),
            ("windows", "location", "next"),
            ("ubuntu", "send", "location"),
            ("windows", "snapshot", "send"),
        ]:
            with self.subTest(step=step):
                root = self.fixture(guest)
                folder = root / "notebook"
                shutil.copyfile(folder / (old + ".png"), folder / (step + ".png"))
                with self.assertRaisesRegex(AssertionError, f"notebook/{step}.png"):
                    study["grade"](root)
