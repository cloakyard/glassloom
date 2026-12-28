"""Regression cases for the Orbit allocation and optical evidence gates."""
from contextlib import redirect_stdout
from copy import deepcopy
import gzip
from io import StringIO
import json
from pathlib import Path
import runpy
import unittest

study = runpy.run_path(str(Path(__file__).with_name("verify-orbit-replay.py")))
proof = study["RECORDINGS"]
verify = runpy.run_path(str(proof.parents[2] / "reference/Orbit/WebKit/replay.py"))["verify"]


class OrbitReplay(unittest.TestCase):
    def test_upload_order_preserves_the_full_inventory(self):
        report = json.loads((proof / "metal.json").read_bytes())
        swapped = deepcopy(report)
        swapped["retry"][1]["textures"].reverse()
        for entry in (report, swapped):
            with redirect_stdout(StringIO()):
                study["check_renderer"](entry, "Apple M2 Max")
        for case in ("duplicate", "wrong-role", "wrong-shape", "changed-pixels"):
            with self.subTest(case=case):
                trial = deepcopy(report)
                fallback = trial["blocked"][1]
                ink = next(t for t in fallback["textures"] if t.get("foreground"))
                if case == "duplicate":
                    fallback["textures"].append(ink.copy())
                    fallback["requestedTextureBytes"] += 288 * 44 * 4
                elif case == "wrong-role":
                    ink.pop("foreground")
                elif case == "wrong-shape":
                    target = next(t for t in fallback["textures"] if t["levels"] == 1 and not t.get("foreground"))
                    target["width"], target["height"] = target["height"], target["width"]
                else:
                    fallback["screenshots"]["held"] = fallback["screenshots"]["initial"]
                with self.assertRaises(AssertionError):
                    study["check_renderer"](trial, "Apple M2 Max")

    def test_successful_input_cannot_mask_opaque_or_static_glass(self):
        trace = json.loads(gzip.decompress((proof / "iPhone/contact.json.gz").read_bytes()))
        with redirect_stdout(StringIO()):
            verify(trace)
        for field in ("live", "thumbLive", "tabLive", "changed"):
            with self.subTest(field=field):
                trial = deepcopy(trace)
                for row in trial["pixels" if field == "changed" else "frames"]:
                    row[field] = 0
                with self.assertRaises(AssertionError), redirect_stdout(StringIO()):
                    verify(trial)
