"""Negative controls for the foreground Windows default glass study."""
import json
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

STUDY = runpy.run_path(str(Path(__file__).with_name("verify-default-windows.py")))
DARK = STUDY["PROOF"] / "shapes-dark"


class WindowsDefaultTest(unittest.TestCase):
    def inputs(self):
        return json.loads((DARK / "turns/inputs.json").read_text())

    def test_missing_or_reversed_key(self):
        for keys in ("LL", "LRL"):
            rows = self.inputs()
            rows[-2]["keys"] = keys
            with self.assertRaises(AssertionError):
                STUDY["inputs"](rows)

    def test_duplicate_burst_does_not_prove_delay(self):
        rows = self.inputs()
        late = rows[-2]["times"]
        late[1] = late[0] + .001
        with self.assertRaises(AssertionError):
            STUDY["inputs"](rows)

    def test_stale_lens_over_the_correct_backdrop(self):
        motion = STUDY["MOTION"]
        regions, native, _ = motion["reference_frames"](motion["ROOT"], "dark")
        read = motion["SHAPES"]["read"]

        def stale(path, scale):
            image = read(path, scale)
            if path.name == "delayed.png":
                region, body = regions[0]
                image[region][body] = read(path.with_name("rapid.png"), scale)[region][body]
            return image

        with patch.dict(motion["SHAPES"], read=stale):
            with self.assertRaisesRegex(AssertionError, "delayed"):
                STUDY["turns"](DARK, regions, native)
