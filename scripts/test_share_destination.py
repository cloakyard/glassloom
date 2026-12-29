"""Reject stale or partial Web Share destination reports."""

import json
import runpy
import unittest
from copy import deepcopy
from pathlib import Path

STUDY = runpy.run_path(str(Path(__file__).with_name("check-webkit-share")))


class ShareDestination(unittest.TestCase):
    def test_incomplete_or_wrong_observations(self):
        for model in STUDY["MODELS"]:
            original = json.loads((STUDY["SAVED"] / (model + ".json")).read_text())
            for error in (
                "wrong-export",
                "disabled",
                "inactive",
                "missing",
                "focus",
                "busy",
                "payload",
                "visibility",
                "native",
                "outcome",
            ):
                report = deepcopy(original)
                web = report["web"]
                rows = web["outcomes"]
                with (
                    self.subTest(model=model, error=error),
                    self.assertRaises(AssertionError),
                ):
                    if error == "wrong-export":
                        report["saved"][0]["utf8"] = "Lagoon "
                    elif error == "disabled":
                        web["policy"]["disabled"] = False
                    elif error == "inactive":
                        web["policy"]["active"] = False
                    elif error == "missing":
                        report["headers"].pop()
                    elif error == "focus":
                        rows[1]["focus"] = False
                    elif error == "busy":
                        rows[2]["marked"] = True
                    elif error == "payload":
                        rows[3]["preview"] = "Lagoon"
                    elif error == "visibility":
                        rows[-1]["visibility"] = []
                    elif error == "native":
                        report["headers"][1][3] += 4
                    elif error == "outcome":
                        rows[3]["result"] = "Cancelled"
                    STUDY["verify"](report, model)


if __name__ == "__main__":
    unittest.main()
