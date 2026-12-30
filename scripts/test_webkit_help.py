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
        dialogs = json.loads((SAVED.parents[1] / "help-routing/web.json").read_text())
        self.assertEqual(dialogs["version"], web["version"])
        frames = (SAVED / "accessibility.txt").read_text().splitlines()
        latest = frames[frames.index(web["version"]) + 1:]
        for model in STUDY["MODELS"]:
            self.assertEqual(json.loads((SAVED / (model + ".json")).read_text())["module"], web["version"])
            start = latest.index(model)
            observed = latest[start + 1:start + 3]
            STUDY["check_frames"](model, observed)
            for regression in ([], observed[:1], observed * 2,
                               [observed[0].replace("44.0, 44.0", "10.0, 22.0"), observed[1]],
                               [observed[0], observed[1][:-1] + "3"]):
                with self.assertRaises(ValueError):
                    STUDY["check_frames"](model, regression)
        cases = [(run["engine"], run["touch"]) for run in web["runs"]]
        self.assertCountEqual(cases, [(engine, touch) for engine in ("chromium", "webkit", "firefox")
                                      for touch in (False, True)])
        for run in web["runs"]:
            with self.subTest(engine=run["engine"], touch=run["touch"]):
                diameter = 44 if run["touch"] else 24
                self.assertEqual(run["width"], diameter)
                self.assertEqual([face["radius"] for face in run["faces"]], [diameter / 2] * 2)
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
