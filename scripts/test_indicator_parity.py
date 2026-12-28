"""Guard the mobile indicator comparison against stale visual and accessible values."""
from copy import deepcopy
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest

grade = runpy.run_path(str(Path(__file__).with_name("verify-indicator-parity.py")))
folder = grade["PROOF"] / "web/chromium/light"
references = {(v["platform"], v["percent"]): v
              for v in grade["read"](grade["ROOT"] / "apple-27/catalog/indicators-all.json")
              if v["appearance"] == "light"}


class IndicatorParity(unittest.TestCase):
    def test_reversed_and_stale_fills(self):
        picture = grade["image"](folder / "quarter.png")
        for control, tile in (("ProgressView", picture[:40]), ("Gauge", picture[32:])):
            target = references["iOS", 25][control]
            grade["check_bar"](tile, target, 72)
            with self.subTest(control=control, fault="reversed"), self.assertRaises(AssertionError):
                grade["check_bar"](tile[:, ::-1], target, 72)
            with self.subTest(control=control, fault="stale"), self.assertRaises(AssertionError):
                grade["check_bar"](tile, references["iOS", 75][control], 216)

    def test_focus_accessibility_and_interrupted_values(self):
        original = grade["read"](folder / "trace.json")
        with TemporaryDirectory() as temp:
            path = Path(temp)
            for image in folder.glob("*.png"):
                (path / image.name).symlink_to(image)
            for fault in ("focus", "role", "old-value", "late-update", "busy", "edits"):
                with self.subTest(fault=fault):
                    report = deepcopy(original)
                    samples = report["samples"]
                    if fault == "focus":
                        samples["forward"]["focus"] = "change"
                    elif fault == "role":
                        samples["quarter"]["tree"][1][1] = "progressbar"
                    elif fault == "old-value":
                        samples["three-quarters"]["tree"][0][3] = 1
                    elif fault == "late-update":
                        report["changes"][2][2][1] = .25
                    elif fault == "busy":
                        report["wait"][0] = .75
                    else:
                        samples["passive"]["edits"] += 1
                    (path / "trace.json").write_text(json.dumps(report))
                    with self.assertRaises(AssertionError):
                        grade["check_folder"](path, "chromium", references)
