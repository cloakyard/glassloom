"""Checks for false positives in the masked and plain input replays."""
from copy import deepcopy
from pathlib import Path
import runpy
import unittest

grade = runpy.run_path(str(Path(__file__).with_name("verify-field-parity.py")))


class FieldReplay(unittest.TestCase):
    def test_intermediate_states_and_pixels(self):
        native = grade["read"](grade["ROOT"] / "results.json")["dark"]["swiftui"]
        trial = grade["read"](grade["WEB"])["browsers"]["webkit"]["dark"]
        grade["check_web"](trial, native)
        for field, key, value in [
            ("focus", 1, [240, 240]), ("selection", 0, [68, 90]),
            ("blocked", 2, False), ("detached", 4, True), ("mask", 2, [74, 78]),
            ("states", "left", [4, 0, "name", 4, 0, 0]),
            ("states", "blocked-cut", [5, 0, "password", 0, 0, 0]),
            (None, "sameMask", False), (None, "raw", "unwanted data")
        ]:
            with self.subTest(key=key, field=field):
                bad = deepcopy(trial)
                (bad[field] if field else bad)[key] = value
                with self.assertRaises(AssertionError):
                    grade["check_web"](bad, native)
