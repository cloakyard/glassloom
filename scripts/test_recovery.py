"""Regression checks for false positives when a surface is replaced."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "evidence/renderer/recovery"
spec = importlib.util.spec_from_file_location("recovery", HERE / "verify-recovery.py")
recovery = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recovery)


class Recovery(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for src in (DATA / "linux/light/x11-1").iterdir():
            (self.root / src.name).symlink_to(src)

    def substitute(self, name, source):
        file = self.root / name
        file.unlink()
        file.symlink_to(source)

    def test_first_x11_draw_was_stale_despite_success(self):
        for scale in (1, 2):
            first = DATA / f"first/x11-{scale}"
            self.assertIn("presented=true", (first / "recovery.log").read_text())
            stale = recovery.frame(first, "initial-recovered-a")
            self.assertTrue((stale == recovery.frame(first, "initial-b")).all())
            self.assertFalse((stale == recovery.frame(first, "initial-a")).all())
        self.substitute("initial-recovered-a.png", DATA / "first/x11-1/initial-recovered-a.png")
        with self.assertRaisesRegex(AssertionError, "stale or changed"):
            recovery.check(self.root, 1, "light", False)

    def test_duplicate_control_cannot_pass(self):
        self.substitute("initial-b.png", self.root / "initial-a.png")
        with self.assertRaisesRegex(AssertionError, "unchanged backdrop"):
            recovery.check(self.root, 1, "light", False)

    def test_wrong_scale_or_appearance_cannot_pass(self):
        for scale, theme in [(2, "light"), (1, "dark")]:
            with self.assertRaises(AssertionError):
                recovery.linux_events(self.root, scale, theme)

    def test_missing_loss_event_cannot_pass(self):
        trace = self.root / "recovery.log"
        lines = trace.read_text().splitlines()
        trace.unlink()
        trace.write_text("\n".join(lines[2:]))
        with self.assertRaises(AssertionError):
            recovery.linux_events(self.root, 1, "light")
