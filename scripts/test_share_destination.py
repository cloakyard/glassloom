"""Reject stale or partial Web, Mac and Windows share destination reports."""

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


class MacDestination(unittest.TestCase):
    def setUp(self):
        mac = runpy.run_path(str(Path(__file__).with_name("verify-share-mac.py")))
        self.check = mac["verify_picker"]
        self.path = mac["ARCHIVE"]

    def read(self, name):
        return json.loads((self.path / f"{name}.json").read_text())

    def test_placement_and_opening(self):
        native = self.read("native")
        self.check(self.read("system"), native=native)
        with self.assertRaises(ValueError):
            self.check(self.read("placement-before"), native=native)
        for key, value in [("dy", 189), ("dx", -260.5), ("samples", 1), ("maxAnchorDrift", 2)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                rows = self.read("system")
                rows[0]["geometry"][key] = value
                self.check(rows, native=native)

    def test_focus_retries_and_discard(self):
        self.check(self.read("picker"))
        for index, key, value in [
            (0, "active", False), (1, "outcome", "postcard 2 Cancelled"),
            (2, "waiting", {"focused": False, "enabled": True}),
            (3, "received", "https://example.org/"), (4, "receipt", {}),
            (5, "returned", {"focused": False, "enabled": True}),
        ]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                rows = self.read("picker")
                rows[index][key] = value
                self.check(rows)
        rows = self.read("picker")
        with self.assertRaises(ValueError):
            self.check(rows[:-1])
        rows[1]["receipt"]["saved"] = rows[1]["received"]
        with self.assertRaises(ValueError):
            self.check(rows)


class WindowsDestination(unittest.TestCase):
    def test_sheet_motion_and_reduced_travel(self):
        study = runpy.run_path(str(Path(__file__).with_name("verify-share-windows.py")))
        for name in ("before", "motion", "reduced"):
            saved = json.loads((study["ARCHIVE"] / f"{name}.json").read_text())
            study["check"](saved, name)
            for field, value in [("animations", not saved["animations"]), ("restored", False)]:
                with self.subTest(name=name, field=field), self.assertRaises(ValueError):
                    study["check"](dict(saved, **{field: value}), name)
            frames = saved["cases"][0]["opened"]
            if name == "motion":
                del frames[1:-2]
            else:
                frames.insert(1, [5, 202, 202, 323])
            with self.subTest(name=name), self.assertRaises(ValueError):
                study["check"](saved, name)

    def test_native_transfer_and_external_escape(self):
        study = runpy.run_path(str(Path(__file__).with_name("verify-share-windows.py")))
        for name, changes in [
            ("delivery", [
                (0, "receivedLink", study["URL"].split("#")[0]),
                (0, "receivedText", study["URL"].split("?")[0]),
                (0, "events", ["postcard 3 Cancelled"]),
                (1, "receivedText", study["TEXT"].replace("•", "-")),
                (1, "receivedLink", study["URL"]),
                (2, "receivedText", study["URL"]),
                (3, "beforeCount", 4),
                (4, "dismissal", "Other app"),
                (5, "returned", False),
                (5, "reenabled", 5),
            ]),
            ("keyboard", [(0, "keyCycles", 1), (1, "openAfterEscape", 1),
                          (1, "events", ["postcard 3 Cancelled"])]),
        ]:
            saved = json.loads((study["ARCHIVE"] / f"{name}.json").read_text())
            study["check"](saved, name)
            for position, key, value in changes:
                report = deepcopy(saved)
                report["cases"][position][key] = value
                with self.subTest(study=name, key=key), self.assertRaises(ValueError):
                    study["check"](report, name)

    def test_stale_flyout_and_missing_return(self):
        study = runpy.run_path(str(Path(__file__).with_name("verify-share-windows.py")))
        original = json.loads((study["ARCHIVE"] / "session.json").read_text())
        study["check"](original)
        for key, value in (("opened", False), ("flyout", "CopyLinkButton"),
                           ("preview", None), ("copied", study["URL"].split("#")[0]),
                           ("beforeCount", 3), ("events", ["postcard 3 HandedOff"]),
                           ("returned", False), ("enabled", False)):
            report = deepcopy(original)
            report["cases"][2][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                study["check"](report)
        for position in (4, 5):
            for field, wrong in (("dismissal", "Escape"), ("openAfterEscape", 1),
                                 ("returned", False),
                                 ("events", original["events"][:position])):
                report = deepcopy(original)
                report["cases"][position][field] = wrong
                with self.subTest(position=position, field=field), self.assertRaises(ValueError):
                    study["check"](report)
        original["events"].append("postcard 2 Cancelled")
        with self.assertRaises(ValueError):
            study["check"](original)


if __name__ == "__main__":
    unittest.main()
