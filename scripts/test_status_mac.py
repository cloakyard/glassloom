"""Reject stale activation, wrong keyboard targets, duplicate action, and bad placement."""

import json
import runpy
import unittest
from pathlib import Path
from shutil import copyfile, copytree
from tempfile import TemporaryDirectory

STUDY = runpy.run_path(str(Path(__file__).with_name("verify-status-mac.py")))
ARCHIVE = STUDY["ARCHIVE"]


class StatusReplay(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        for src in ARCHIVE.iterdir():
            if src.is_file():
                copyfile(src, self.folder / src.name)

    def test_failed_activation(self):
        path = self.folder / "glassloom.json"
        after = json.loads(path.read_text())
        before = json.loads((ARCHIVE / "before/glassloom.json").read_text())
        self.assertEqual(before[1]["step"], "menu")
        self.assertNotIn("menu", before[1])
        self.assertEqual(before[1]["focus"], ["AXWindow", "Lightbox"])
        after[1] = before[1]
        path.write_text(json.dumps(after))
        with self.assertRaises(AssertionError):
            STUDY["verify"](self.folder)

    def test_disconnected_device_cannot_keep_the_opening_selection(self):
        path = self.folder / "glassloom.json"
        current = json.loads(path.read_text())
        previous = json.loads((ARCHIVE / "before/disconnect.json").read_text())
        stale = next(row for row in previous if row["step"] == "offline")
        self.assertEqual(stale["selected"], ["Take Photo"])
        self.assertEqual(stale["enabled"], [True, False, True])
        row = next(row for row in current if row["step"] == "offline")
        for key in ("enabled", "selected", "focus"):
            row[key] = stale[key]
        path.write_text(json.dumps(current))
        with self.assertRaises(AssertionError):
            STUDY["verify"](self.folder)

    def test_interrupted_focus_or_geometry(self):
        path = self.folder / "glassloom.json"
        text = path.read_text()
        for step, key, wrong in (
            ("cancel", "focus", ["AXWindow", "Lightbox"]),
            ("return-menu", "front", "owner"),
            ("import", "front", "owner"),
            ("active-menu", "front", "peer"),
            ("inline-scan", "detached", [1084, 34, 129, 82]),
            ("skip", "detached", [1084, 37, 129, 82]),
            ("tablet-sketch", "selected", ["Take Photo"]),
            ("tablet-menu", "enabled", [False, True, False]),
            ("offline", "enabled", [True, False, True]),
            ("offline", "selected", ["Take Photo"]),
            ("stale-enter", "front", "owner"),
            ("reconnect", "enabled", [False, False, False]),
            ("reconnect-enter", "selected", ["Take Photo"]),
            ("retain-photo", "selected", []),
            ("new-sketch", "focus", ["AXMenu", "Capture"]),
            ("switch-source", "selected", ["Add Sketch"]),
            ("switch-enter", "selected", ["Scan Document"]),
            ("offline-enter", "selected", ["Take Photo"]),
            ("hold-photo", "selected", []),
            ("hold-offline", "enabled", [True, False, False]),
            ("hold-online", "enabled", [False, False, False]),
            ("release-photo", "front", "owner"),
            ("fresh-photo", "focus", ["AXMenu", "Capture"]),
            ("handoff-enter", "focus", ["AXButton", "Capture"]),
            ("camera-photo", "enabled", [True, False, True]),
            ("deactivate-panel", "Done", [0, 0, 88, 28]),
            ("advance", "focus", ["AXButton", "Next device"]),
            ("panel", "front", "owner"),
            ("done", "front", "owner"),
            ("active-cancel", "focus", ["AXWindow", ""]),
            ("inline-advance", "focus", ["AXButton", "Next device"]),
            ("inline-panel", "detached", [1089, 35, 288, 162]),
            ("reopen", "detached", [1010, 70, 288, 162]),
            ("refreshed", "Next device", [1107, 149, 100, 28]),
            ("scan", "selected", []),
            ("menu", "menu", [1200, 32, 129, 82]),
        ):
            rows = json.loads(text)
            next(r for r in rows if r["step"] == step)[key] = wrong
            path.write_text(json.dumps(rows))
            with self.subTest(step=step), self.assertRaises(AssertionError):
                STUDY["verify"](self.folder)

    def test_owner_must_release_each_status_window_and_registration(self):
        for kind in ("menu", "panel"):
            path = self.folder / f"{kind}-close.json"
            text = path.read_text()
            for key, value in (("windowsAfter", 1), ("itemAfter", True), ("peerFrontAfter", False)):
                path.write_text(json.dumps({**json.loads(text), key: value}))
                with self.subTest(kind=kind, key=key), self.assertRaises(AssertionError):
                    STUDY["verify"](self.folder)
            path.write_text(text)

    def test_unavailable_or_retargeted_command_must_not_commit(self):
        path = self.folder / "actions.tsv"
        before = path.read_text()
        for source in ("Offline", "Camera"):
            path.write_text(before + f"Delta survey\t{source}\tStandard\t4\n")
            with self.subTest(source=source), self.assertRaises(AssertionError):
                STUDY["verify"](self.folder)

    def test_double_action(self):
        with (self.folder / "actions.tsv").open("a") as file:
            file.write("Field record\tScanner\tStandard\t2\n")
        with self.assertRaises(AssertionError):
            STUDY["verify"](self.folder)


class StatusMotion(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.motion = runpy.run_path(str(Path(__file__).with_name("verify-status-motion.py")))
        self.folder = Path(tmp.name) / "glass-menu"
        copytree(ARCHIVE / "motion/glass-menu", self.folder)

    def test_rejects_stale_selection_after_lift_or_reconnect(self):
        path = self.folder / "events.json"
        original = path.read_text()
        for action in ("miss-released", "Scanner", "replace-released"):
            report = json.loads(original)
            event = next(e for e in report["events"] if e["action"] == action)
            event["selected"] = ["Scan Document"]
            path.write_text(json.dumps(report))
            with self.subTest(action=action), self.assertRaises(ValueError):
                self.motion["check"](self.folder)

    def test_accessibility_selection_alone_does_not_prove_a_visible_highlight(self):
        copyfile(self.folder / "open.png", self.folder / "dragged.png")
        with self.assertRaisesRegex(ValueError, "highlight"):
            self.motion["check"](self.folder)

    def test_rejects_duplicate_drag_activation(self):
        path = self.folder / "events.json"
        report = json.loads(path.read_text())
        report["actions"].append(report["actions"][1])
        path.write_text(json.dumps(report))
        with self.assertRaisesRegex(ValueError, "duplicate callback"):
            self.motion["check"](self.folder)

    def test_rejects_snapped_exit(self):
        from PIL import Image

        path = self.folder / "alpha.png"
        with Image.open(path) as img:
            snapped = img.point(lambda a: 255 if a > 128 else 0)
        snapped.save(path)
        with self.assertRaisesRegex(ValueError, "missing exit samples"):
            self.motion["check"](self.folder)


if __name__ == "__main__":
    unittest.main()
