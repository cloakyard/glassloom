"""A correct final form must not hide a lost edit or a transient focus change."""
from copy import deepcopy
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest

study = runpy.run_path(str(Path(__file__).with_name("verify-form-parity.py")))
proof = study["PROOF"]


class FormParity(unittest.TestCase):
    def test_transient_changes(self):
        report = study["load"](proof / "web.json")
        native = study["reference"](proof / "swiftui.json")
        focus = study["load"](study["focus"]["ARCHIVE"] / "mac/results.json")["focus"]
        study["web"](proof / "web.json", native, focus)
        for step, key, wrong in (("next", "values", native["drop"]), ("compact", "focus", "Drop"),
                                 ("restored", "values", native["wide"])):
            with self.subTest(step=step), TemporaryDirectory() as temp:
                trial = deepcopy(report)
                rows = trial["engines"]["webkit"]["dark"]["snapshots"]
                next(row for row in rows if row["step"] == step)[key] = wrong
                path = Path(temp) / "web.json"
                path.write_text(json.dumps(trial))
                with self.assertRaises(AssertionError):
                    study["web"](path, native, focus)
