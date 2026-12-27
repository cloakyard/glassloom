#!/usr/bin/env python3
"""Check the archived Mac inspector receipts and PNGs without running GPUI."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/macos/inspection/controls/replays.json"
REGRESSIONS = {"native/views": ("release", 1), "native/range": ("cancel", 2)}
# Preserve the scope of this study even when the live catalog grows.
SCENARIOS = {"native/scroll": 3, "native/range": 8, "native/command": 6,
             "native/tabs": 4, "native/views": 10, "native/strength": 2, "native/soundings": 3}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify_batch(batch, before):
    for key in ("input", "build"):
        require(re.fullmatch(r"[0-9a-f]{64}", batch[key]), f"invalid {key} fingerprint")
    scenes = batch["scenes"]
    if not before:
        require({k: len(v["scenarios"]) for k, v in scenes.items()} == SCENARIOS,
                "incomplete control study")
    used = set()
    totals = dict(scenes=len(scenes), scenarios=0, frames=0, checks=0,
                  failures=0, callbacks=0, contacts=0, actions=0)
    for scene, entry in scenes.items():
        for key in ("source", "implementation"):
            relative = Path(entry[key])
            path = (ROOT / relative).resolve()
            require(not relative.is_absolute() and path.is_relative_to(ROOT) and path.is_file(),
                    f"{scene} missing {key}")
        require(entry["scenarios"], f"empty scene {scene}")
        for scenario, report in entry["scenarios"].items():
            name = f"{scene}/{scenario}"
            require(report["status"] == ("failed" if before else "passed")
                    and bool(report["failures"]) == before, f"{name} status")
            frames = report["checkpoints"]
            stages = [p["stage"] for p in frames]
            if not before and scene in ("native/views", "native/tabs"):
                require(stages[-2:] == ["landing", "final"]
                        and [p["input"] for p in frames[-2:]] ==
                        [{"kind": "wait-ms", "args": ms} for ms in (720, 16)],
                        f"{name} missing resting render")
            require(len(stages) >= 3 and stages[0] == "initial" and stages[-1] == "final"
                    and len(set(stages)) == len(stages), f"{name} stages")
            require(all(type(p["checked"]) is int and p["checked"] > 0 for p in frames)
                    and sum(p["checked"] for p in frames) == report["checked"], f"{name} checks")
            used.update(p["image"] for p in frames)
            totals["scenarios"] += 1
            totals["frames"] += len(frames)
            totals["checks"] += report["checked"]
            totals["failures"] += len(report["failures"])
            totals["callbacks"] += frames[-1]["changes"]
            totals["contacts"] += sum(p["input"]["kind"] == "contact" for p in frames)
            totals["actions"] += sum(len(p.get("actions", [])) for p in frames)
    totals["uniqueImages"] = len(used)
    require(batch["totals"] == totals, f"incorrect totals, expected {totals}")
    return used


def verify_regressions(before, after):
    require(before.keys() == REGRESSIONS.keys(), "expected both lost-button regressions")
    for scene, (stage, value) in REGRESSIONS.items():
        reports = before[scene]["scenarios"]
        require(list(reports) == ["lost-button"], f"{scene} unexpected original scenario")
        old = reports["lost-button"]
        new = after[scene]["scenarios"]["lost-button"]
        a, b = old["checkpoints"], new["checkpoints"]
        stages = [p["stage"] for p in a]
        # The new tab replay records both the landing and the resting paint.
        if scene == "native/views":
            b = b[:-2] + b[-1:]
        require(stages == [p["stage"] for p in b] and a[0]["image"] == b[0]["image"]
                and a[-1]["input"]["kind"] == b[-1]["input"]["kind"] == "wait-ms"
                and [p["input"] for p in a[:-1]] == [p["input"] for p in b[:-1]],
                f"{scene} mismatched lost-button inputs")
        expected = {f"{s}.{k}": v for s in (stage, "final")
                    for k, v in (("value", value), ("changes", 1))}
        failures = old["failures"]
        require(len(failures) == len(expected) and all(f["expected"] == 0 for f in failures)
                and {f["check"]: f["actual"] for f in failures} == expected, f"{scene} original failures")
        for s in (stage, "final"):
            i = stages.index(s)
            require((a[i]["value"], a[i]["changes"]) == (value, 1)
                    and b[i]["value"] == b[i]["changes"] == 0, f"{scene} {s} regression")
        require(a[-1]["image"] != b[-1]["image"], f"{scene} unchanged final capture")


def verify(path):
    doc = json.loads(path.read_bytes())
    require((doc["schema"], doc["phase"], doc["backend"]) == (1, "replay", "macos"), "wrong archive")
    settings = doc["settings"]
    expected = dict(backend="macos", renderer="metal", nativeWindow="hidden",
                    activation="simulated", capture="frames", watch=False,
                    viewport={"width": 360, "height": 200})
    preferences = ("reducedMotion", "reducedTransparency", "increasedContrast")
    require(all(settings[k] == v for k, v in expected.items()) and settings["scale"] > 0
            and settings["appearance"] in ("Light", "Dark") and settings["adapter"]
            and settings["os"].startswith("macOS ") and all(type(settings[k]) is bool for k in preferences),
            "invalid capture settings")
    size = tuple(settings["scale"] * settings["viewport"][k] for k in ("width", "height"))
    used = verify_batch(doc["before"], True) | verify_batch(doc["after"], False)
    verify_regressions(doc["before"]["scenes"], doc["after"]["scenes"])
    require(used == doc["images"].keys(), "missing or unused image entries")
    require(len({img["sha256"] for img in doc["images"].values()}) == len(used),
            "multiple names for identical PNGs")
    for name, image in doc["images"].items():
        require(re.fullmatch(r"images/[a-z0-9-]+\.png", name), f"unexpected image path {name}")
        png = (path.parent / name).read_bytes()
        require(hashlib.sha256(png).hexdigest() == image["sha256"], f"{name} SHA-256")
        require(png.startswith(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR")
                and struct.unpack(">II", png[16:24]) == (image["width"], image["height"]) == size,
                f"{name} PNG dimensions")
    totals = doc["after"]["totals"]
    print(f"Verified {totals['scenarios']} passing scenarios, {totals['checks']} checks, "
          f"both original failures and {len(used)} PNGs.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", nargs="?", type=Path, default=ARCHIVE)
    try:
        verify(parser.parse_args().archive)
    except (OSError, KeyError, ValueError, TypeError, AttributeError, struct.error) as error:
        raise SystemExit(f"Invalid inspection archive — {error}") from None
