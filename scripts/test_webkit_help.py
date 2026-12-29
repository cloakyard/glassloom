"""Reject missed taps, stale frames and focus errors in the WebKit HelpLink study."""

from copy import deepcopy
import json
from pathlib import Path
import runpy
import unittest

STUDY = runpy.run_path(str(Path(__file__).with_name("check-webkit-help")))
SAVED = Path(__file__).resolve().parents[1] / "evidence/verification/help-web/touch"


class HelpRoute(unittest.TestCase):
    def test_accessible_targets(self):
        # The CSS hit area stayed 44 px even when WebKit exposed just the
        # glyph to accessibility. Read the independent XCTest frame records.
        web = json.loads((SAVED.parent / "results.json").read_text())
        frames = (SAVED / "accessibility.txt").read_text().splitlines()
        latest = frames[frames.index(web["version"]) + 1:]
        for model in STUDY["MODELS"]:
            self.assertEqual(json.loads((SAVED / (model + ".json")).read_text())["module"], web["version"])
            start = latest.index(model)
            self.assertEqual(latest[start + 1], "Help AX Calendar guide (24.0, 140.0, 44.0, 44.0) 42")
            # WebKit maps aria-haspopup="dialog" to Other (1). Accept a
            # native Button (9) if a later runtime changes this mapping.
            self.assertRegex(latest[start + 2], r"^Help AX Calendar help \(92\.0, 140\.0, 44\.0, 44\.0\) [19]$")
        cases = [(run["engine"], run["touch"]) for run in web["runs"]]
        self.assertCountEqual(cases, [(engine, touch) for engine in ("chromium", "webkit", "firefox")
                                      for touch in (False, True)])
        for run in web["runs"]:
            with self.subTest(engine=run["engine"], touch=run["touch"]):
                self.assertIn('link "Calendar guide"', run["name"])
                self.assertNotIn('"?"', run["name"])
                self.assertEqual(run["disabled"], '- link "Calendar guide" [disabled]')

    def test_failures(self):
        for model in STUDY["MODELS"]:
            report = json.loads((SAVED / (model + ".json")).read_text())
            for index, key, value in [
                (1, "input", "mouse"),
                (1, "live", [False, True]),
                (1, "offset", 0),
                (2, "focus", ""),
                (3, "href", "#arrival"),
                (4, "hashes", ["#arrival", "#guide"]),
                (5, "focus", "guide"),
                (6, "hash", "#guide"),
                (7, "trusted", False),
                (8, "actions", ["open", "open"]),
                (9, "expanded", "true"),
                (9, "focus", "done"),
            ]:
                with self.subTest(model=model, step=index, key=key), self.assertRaises(ValueError):
                    trace = deepcopy(report)
                    trace["records"][index - 1][key] = value
                    STUDY["verify"](trace, model)


if __name__ == "__main__":
    unittest.main()
