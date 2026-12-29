"""Reject missed taps, stale frames and focus errors in the WebKit HelpLink study."""

from copy import deepcopy
import json
from pathlib import Path
import runpy
import unittest

STUDY = runpy.run_path(str(Path(__file__).with_name("check-webkit-help")))
SAVED = Path(__file__).resolve().parents[1] / "evidence/verification/help-web/touch"


class HelpRoute(unittest.TestCase):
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
