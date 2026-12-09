"""Reject substitutions that would make the Settings replay look successful."""
from copy import deepcopy
import json
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory
import unittest

study = run_path(str(Path(__file__).with_name("verify-library-settings.py")))


class SettingsReplayTest(unittest.TestCase):
    def test_rejects_duplicate_window_stale_search_and_unconfirmed_action(self):
        source = study["ARCHIVE"] / "light" / "gpui"
        original = json.loads((source / "observations.json").read_text())
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for path in [*source.glob("*.png"), source / "readback.json"]:
                (folder / path.name).symlink_to(path)
            for failure in ("duplicate", "consumed key", "AX error"):
                with self.subTest(failure=failure):
                    report = deepcopy(original)
                    rows = {s["state"]: s for s in report["states"]}
                    if failure == "duplicate":
                        rows["reused"]["window"] += 1
                    elif failure == "consumed key":
                        labels = rows["typed"]["labels"]
                        labels[labels.index("4 places")] = "1 place"
                    else:
                        report["secondLinkAX"] = "AXPress -25205"
                    (folder / "observations.json").write_text(json.dumps(report))
                    with self.assertRaises(AssertionError):
                        study["grade"](folder, "light", "gpui", True)
