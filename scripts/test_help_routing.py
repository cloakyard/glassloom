"""Exercise regressions at the open Help trigger and the surrounding backdrop."""

import json
from pathlib import Path
import runpy
import unittest

study = runpy.run_path(str(Path(__file__).with_name("verify-help-routing.py")))


class OpenHelp(unittest.TestCase):
    def test_never_reveal_a_covered_half(self):
        current = study["ARCHIVE"] / "glassloom-covered.json"
        study["grade_covered"](json.loads(current.read_text()))
        # Earlier builds exposed the blocked half only while the panel was open.
        with self.assertRaises(AssertionError):
            study["grade_covered"](json.loads((current.parent / "before" / current.name).read_text()))

    def test_reject_incorrect_routing(self):
        for host, width in (("glassloom", 24), ("glassloom-touch", 44)):
            raw = (study["ARCHIVE"] / f"{host}.json").read_text()
            study["grade_mac"](host, width, json.loads(raw))
            for index, field, mistake in [
                (1, "helpCenter", ["AXWindow", "Almanac"]),
                (1, "inside", [True, False, True, True]),
                (1, "siblingHit", ["AXCheckBox", "Desktop"]),
                (2, "activations", 1),
                (2, "focus", ["AXButton", "Calendar help"]),
                (3, "siblingHit", ["AXWindow", "Almanac"]),
                (9, "activations", 6),
                (9, "focus", ["AXButton", "Done"]),
            ]:
                with self.subTest(host=host, index=index, field=field):
                    rows = json.loads(raw)
                    rows[index][field] = mistake
                    with self.assertRaises(AssertionError):
                        study["grade_mac"](host, width, rows)


if __name__ == "__main__":
    unittest.main()
