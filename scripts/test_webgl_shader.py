"""Check that the WebGL dock cuts track the shared material conditions."""

from pathlib import Path
import re
import runpy
import unittest

GENERATOR = runpy.run_path(str(Path(__file__).with_name("webgl-shader.py")))
SOURCE = GENERATOR["SOURCE"].read_text()


class DockShader(unittest.TestCase):
    def test_cuts_preserve_tab_and_button_paths(self):
        marked = GENERATOR["mark_dock"](SOURCE)
        parts = re.split(r"^// @except-dock\n(.*?)^// @end-general\n", marked, flags=re.M | re.S)
        self.assertEqual("".join(parts), SOURCE)
        active, omitted = "".join(parts[::2]), "".join(parts[1::2])
        for expression in ("if tab && turn > 0.0", "if button {", "if reading && frost == 0.0"):
            self.assertIn(expression, active)
        for expression in ("if !tab {", "if material.members == 0.0", "material.diameters.z < 0.0",
                           "member = continuous_member", "let fringe = split * gradient.rb"):
            self.assertIn(expression, omitted)
            self.assertNotIn(expression, active)

    def test_changed_or_ambiguous_branches_stop_generation(self):
        for case, source in {
            "changed tab test": SOURCE.replace("if tab && turn > 0.0", "if tab && turn > 0.5"),
            "extra bevel": SOURCE.replace("if !tab {", "if !tab || lifted {"),
            "duplicate": SOURCE + "\n    if continuous {\n        unused();\n    }\n",
            "else": SOURCE.replace("if continuous {", "if continuous {\n        } else {"),
        }.items():
            with self.subTest(case=case), self.assertRaises(ValueError):
                GENERATOR["mark_dock"](source)

    def test_nested_variant_boundaries_are_rejected(self):
        source = GENERATOR["mark_dock"](SOURCE)
        nested = source.replace("// @except-dock", "// @button-only\n// @except-dock", 1)
        with self.assertRaisesRegex(ValueError, "Nested or unpaired"):
            GENERATOR["sections"](nested, False)


if __name__ == "__main__":
    unittest.main()
