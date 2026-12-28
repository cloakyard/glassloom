"""Regression checks for false positives when a surface is replaced."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "evidence/renderer/recovery"
spec = importlib.util.spec_from_file_location("recovery", HERE / "verify-recovery.py")
recovery = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recovery)


class MetalBackground(unittest.TestCase):
    def test_idle_transparency_requires_fresh_pixels_even_when_opacity_flags_agree(self):
        root = DATA / "backgrounds"
        results = json.loads((root / "results.json").read_text())
        before = root / "before-light"
        conditions = json.loads((before / "conditions.json").read_text())
        with self.assertRaisesRegex(AssertionError, "idle-transparent.png.*stale clear alpha"):
            recovery.check_idle(before, conditions, 2, "light")
        for theme in ("light", "dark"):
            conditions = json.loads((root / theme / "conditions.json").read_text())
            measured = recovery.check_idle(root / theme, conditions, 2, theme)
            self.assertEqual(measured, results[theme]["idle_alpha"])

    def test_blur_requires_one_active_full_size_view_below_metal(self):
        c = dict(windowOpaque=False, layerOpaque=False, effectViews=1, activeBackdrops=1)
        for phase in ("blurred", "blur-resized"):
            self.assertEqual(recovery.check_background(c, phase), "blurred")
            for change in (dict(effectViews=0, activeBackdrops=0), dict(activeBackdrops=0),
                           dict(effectViews=2), dict(layerOpaque=True), dict(windowOpaque=True)):
                with self.subTest(phase=phase, change=change), self.assertRaises(AssertionError):
                    recovery.check_background(c | change, phase)

    def test_stale_blur_and_wrong_clear_alpha_cannot_pass(self):
        for phase, opaque in (("initial", True), ("resized", False), ("unblurred", False), ("restored", True)):
            c = dict(windowOpaque=opaque, layerOpaque=opaque, effectViews=0, activeBackdrops=0)
            self.assertEqual(recovery.check_background(c, phase), "opaque" if opaque else "transparent")
            with self.assertRaisesRegex(AssertionError, "AppKit backdrop"):
                recovery.check_background(c | dict(effectViews=1), phase)
            with self.assertRaisesRegex(AssertionError, "opacity"):
                recovery.check_background(c | dict(layerOpaque=not opaque), phase)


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

    def test_last_reconfiguration_must_redraw_even_when_present_succeeded(self):
        events = []
        for phase, w, h in recovery.PHASES:
            for i in (1, 2):
                for fault in ("Lost", "Outdated", "Suboptimal"):
                    for pos in "ab":
                        name = f"{phase}-{i}-{fault}-{pos}.png"
                        (self.root / name).symlink_to(self.root / f"{phase}-{pos}.png")
                        events.append(f"glass-recovery injected {fault}")
                        if fault == "Lost":
                            events.append(f"glass-recovery replaced {w}x{h} presented=true elapsed_us=12")
                        else:
                            events.append(f"glass-recovery reconfigured {w}x{h} presented=true")
        active = "fixture strength=50 active=true scale=1 bare=false dark=false"
        for file, lines in (("recovery.log", events), ("window.log", [active, *events])):
            path = self.root / file
            path.unlink()
            path.write_text("\n".join(lines))
        report = recovery.check(self.root, 1, "light", False, rounds=2)
        self.assertEqual(report["matched_frames"], 36)
        self.substitute("restored-2-Suboptimal-b.png", self.root / "restored-a.png")
        with self.assertRaisesRegex(AssertionError, "restored-2-Suboptimal-b"):
            recovery.check(self.root, 1, "light", False, rounds=2)

    def test_missing_loss_event_cannot_pass(self):
        trace = self.root / "recovery.log"
        lines = trace.read_text().splitlines()
        trace.unlink()
        trace.write_text("\n".join(lines[2:]))
        with self.assertRaises(AssertionError):
            recovery.linux_events(self.root, 1, "light")
