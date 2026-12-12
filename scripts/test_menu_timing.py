"""Guard the timing study and the source shared with the general shader."""
import copy
import json
from pathlib import Path
import runpy
import unittest

from ordinary_shader import ordinary_shader


ROOT = Path(__file__).resolve().parents[1]
MENU = ROOT/"evidence/interaction/menu"
STUDY = runpy.run_path(str(ROOT/"scripts/verify-menu-timing.py"))


class ShaderTests(unittest.TestCase):
    def test_only_explicit_blocks_are_removed(self):
        before = "shared\n    // @general-only\n    first\n    // @end-general\n"
        after = "    shared again\n// @general-only\nsecond\n// @end-general\nlast"
        self.assertEqual(ordinary_shader(before + after), "shared\n    shared again\nlast")

    def test_invalid_markers(self):
        for text in ("// @end-general", "// @general-only\nx", "// @general-only\n// @general-only"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                ordinary_shader(text)

    def test_standalone_keeps_the_shared_finish(self):
        source = (ROOT/"shaders/glass.wgsl").read_text()
        reduced = ordinary_shader(source)
        self.assertTrue(reduced.startswith(source[:source.index("@fragment fn fragment")]))
        self.assertIn("lit = lifted_edge(", reduced)
        self.assertIn("glass_saturation(color)", reduced)
        self.assertIn("member = continuous_member(", reduced)
        self.assertNotIn("if group {", reduced)
        self.assertNotIn("if button {\n", reduced)


class MenuTimingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.light = json.loads((MENU/"timing/light/results.json").read_text())

    def setUp(self):
        self.windows = copy.deepcopy(self.light["windows"])
        self.pair = self.windows["1/x11-1"]
        self.row = self.pair["ordinary"]

    def grade(self):
        return STUDY["compare"](MENU/"late/light", "light", self.windows)

    def test_both_appearances(self):
        for theme in ("light", "dark"):
            saved = json.loads((MENU/f"timing/{theme}/results.json").read_text())
            pairs = STUDY["compare"](MENU/"late"/theme, theme, saved["windows"])
            self.assertEqual(STUDY["summarize"](pairs), saved["summary"])

    def test_missing_pair(self):
        self.pair.pop("full")
        with self.assertRaisesRegex(AssertionError, "missing shader"):
            self.grade()

    def test_wrong_source(self):
        self.row["timing"][0] = "source=full"
        with self.assertRaisesRegex(AssertionError, "wrong shader"):
            self.grade()

    def test_visible_flash(self):
        self.row["events"]["first_panel"] = "incorrect"
        with self.assertRaisesRegex(AssertionError, "first visible"):
            self.grade()

    def test_later_frame_cannot_replace_first(self):
        index = next(i for i, line in enumerate(self.row["timing"]) if line.startswith("access_us="))
        self.row["timing"].pop(index)
        with self.assertRaisesRegex(AssertionError, "incomplete live"):
            self.grade()

    def test_monotonic_disagreement(self):
        self.row["events"]["menu_ms"] += 15
        with self.assertRaisesRegex(AssertionError, "input clock"):
            self.grade()

    def test_duplicate_probe(self):
        self.row["timing"].append("probe_us=100..120")
        with self.assertRaisesRegex(AssertionError, "duplicate worker"):
            self.grade()

    def test_concurrent_submissions(self):
        self.assertTrue(STUDY["overlaps"]((1, 9), (4, 13)))
        self.assertFalse(STUDY["overlaps"]((1, 4), (4, 13)))
        self.assertFalse(STUDY["overlaps"]((9, 9), (4, 13)))
