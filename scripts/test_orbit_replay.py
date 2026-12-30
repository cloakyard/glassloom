"""Regression cases for the Orbit allocation and optical evidence gates."""
from contextlib import redirect_stdout
from copy import deepcopy
import gzip
from io import StringIO
import json
from pathlib import Path
import runpy
import unittest
from tempfile import TemporaryDirectory

study = runpy.run_path(str(Path(__file__).with_name("verify-orbit-replay.py")))
proof = study["RECORDINGS"]
replay = runpy.run_path(str(proof.parents[2] / "reference/Orbit/WebKit/replay.py"))
verify = replay["verify"]


class OrbitSimulator(unittest.TestCase):
    runtime = "com.apple.CoreSimulator.SimRuntime.iOS-"
    kind = "com.apple.CoreSimulator.SimDeviceType."

    def template(self, model, available=True):
        return dict(name="Renamed simulator", deviceTypeIdentifier=self.kind + model, isAvailable=available)

    def test_hardware_suffix_does_not_break_either_family(self):
        devices = {
            self.runtime + "27-2-iPhone19-4": [self.template("iPhone-17")],
            self.runtime + "27-2": [self.template(model) for model in
                                    ("iPhone-17", "iPad-A16", "iPhone-18", "iPad-Pro")],
        }
        for family, model in (("iPhone", "iPhone-17"), ("iPad", "iPad-A16")):
            self.assertEqual(replay["select"](devices, family), (self.runtime + "27-2", self.kind + model))

    def test_eligible_versions_sort_numerically_and_unavailable_templates_fail(self):
        devices = {
            self.runtime + "26-4": [self.template("iPad-A16")],
            self.runtime + "27-9": [self.template("iPhone-17")],
            self.runtime + "27-10": [self.template("iPhone-18"), self.template("iPad-A16", False)],
            self.runtime + "27-11-beta": [self.template("iPad-A16")],
        }
        self.assertEqual(replay["select"](devices, "iPhone"), (self.runtime + "27-10", self.kind + "iPhone-18"))
        with self.assertRaisesRegex(RuntimeError, "iPad"):
            replay["select"](devices, "iPad")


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

    def test_fresh_scale_requires_live_glass_and_cannot_replace_the_suite(self):
        raw = gzip.decompress((proof / "cold/iPhone/single.json.gz").read_bytes())
        with TemporaryDirectory() as temp, redirect_stdout(StringIO()):
            folder = Path(temp)
            single = folder / "single.json"
            single.write_bytes(raw)
            replay["verify_cold"](folder)
            with self.assertRaisesRegex(AssertionError, "contact.json"):
                replay["verify_pair"](folder, single_scale=True)
            for fault in ("large-start", "missing-glass", "wrong-scale", "solid", "no-motion", "late-loss"):
                data = json.loads(raw)
                if fault == "large-start":
                    data["sizes"][0]["artWidth"] *= 2
                elif fault == "wrong-scale":
                    data["scale"] = data["displayScale"]
                elif fault == "solid":
                    data["reducedTransparency"] = True
                elif fault == "no-motion":
                    data["reducedMotion"] = True
                elif fault == "late-loss":
                    data["graphics"].append({"time": data["pixels"][0]["time"] + 1, "message": "webglcontextlost"})
                else:
                    for frame in data["frames"]:
                        frame["live"] = False
                single.write_text(json.dumps(data))
                with self.subTest(fault=fault), self.assertRaises(AssertionError):
                    replay["verify_cold"](folder)
