#!/usr/bin/env python3
"""Measure serial and parallel full-catalog Metal inspections in both orders."""
import hashlib
import json
import math
from pathlib import Path
import runpy
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
COMMAND = ["node", "site/scripts/inspect.mjs", "suite", "--backend", "macos", "--capture", "frames", "--jobs"]
CATALOG = runpy.run_path(str(ROOT / "scripts/inspect-macos.py"))["CATALOG"]
CASES = [(scene, name) for scene, entry in CATALOG.items() for name in entry["scenarios"]]
GLIDES = {"fast-right", "fast-left", "slow-right", "slow-left"}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def timeline_glide(scenario, frames):
    move, lift, glide, final = frames[-4:]
    require([p["stage"] for p in frames[-4:]] == ["move", "lift", "glide", "final"],
            scenario + " glide order")
    # A skipped animation has fewer callbacks. It cannot stand in for an
    # active glide in a timed comparison, even if it landed correctly.
    elapsed = glide["glideMs"]
    require(100 <= elapsed < 450 and glide["edits"] == [True] and glide["changes"] == 3
            and final["edits"] == [True, False] and final["changes"] == 4,
            scenario + " missed active glide")
    # The 10 pt move takes 33 or 165 ms. Fast strokes project 30 pt,
    # including the 10 pt already displayed. Slow strokes return to lift.
    slow = scenario.startswith("slow-")
    target = 0 if slow else 20
    launch = 10 / .165 if slow else .25 * 10 / .033
    omega = math.tau / (.45 if slow else .36)

    def distance(ms):
        t = ms / 1000
        return target + ((launch - omega * target) * t - target) * math.exp(-omega * t)

    # glideMs is taken after dispatching lift and before the sample paint.
    # The preceding move and completed glide bracket both operations.
    # Both curves are monotone after 100 ms. Allow f32 rail rounding.
    receipt_span = glide["atMs"] - move["atMs"]
    observed = glide.get("glideObservedMs")
    if "railPt" in glide:
        require(glide["railPt"] == 252 and observed is not None, scenario + " glide instrumentation")
    if observed is not None:
        require(elapsed <= observed <= receipt_span, scenario + " paint clock")
    upper = min(450, receipt_span)
    require(elapsed <= upper, scenario + " glide clock")
    low, high = sorted((distance(elapsed), distance(upper)))
    direction = -1 if scenario.endswith("-left") else 1
    travel = direction * (glide["value"] - lift["value"]) * 252
    require(low - .001 <= travel <= high + .001, scenario + " glide travel")
    return dict(scenario=scenario, glideMs=elapsed, glideObservedMs=observed,
                value=glide["value"], travelPt=travel)


def inspect(record, jobs):
    cases = record["results"]
    require(record["status"] == "passed" and record["jobs"] == jobs
            and record["passed"] == len(CASES) and record["phase"] == "suite"
            and [(c["scene"], c["scenario"]) for c in cases] == CASES, "incomplete suite")
    settings = cases[0]["settings"]
    require(settings["capture"] == "frames" and settings["renderer"] == "metal", "unexpected capture")
    state, images, glides = {}, {}, []
    folder = ROOT / "target/inspect" / record["session"] / str(record["generation"]) / "cases"
    for (scene, scenario), case in zip(CASES, cases):
        label = f"{scene}/{scenario}"
        frames = case["observations"]["checkpoints"]
        require(case["status"] == "passed" and not case["failures"] and case["settings"] == settings, label)
        require(case["checked"] == sum(p["checked"] for p in frames), label + " checks")
        stages = [p["stage"] for p in frames]
        require(stages and stages[0] == "initial" and stages[-1] == "final"
                and len(set(stages)) == len(stages)
                and stages == [a["stage"] for a in case["artifacts"]], label + " frames")
        if scene == "native/timeline":
            moving = scenario in GLIDES and not settings["reducedMotion"]
            require(("glide" in stages) == moving, label + " glide coverage")
            if moving:
                glides.append(timeline_glide(scenario, frames))
        for frame, image in zip(frames, case["artifacts"]):
            stage = frame["stage"]
            key = f"{label}/{stage}"
            path = folder / scene / scenario / "replay" / (stage + ".png")
            require(ROOT / image["path"] == path, key + " path")
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            require(digest == image["sha256"], key + " hash")
            images[key] = digest
            state[key] = {k: frame[k] for k in ("stage", "input", "value", "changes", "checked", "simulatedActive")}
            if scene == "native/timeline":
                state[key]["edits"] = frame["edits"]
                if stage == "glide":
                    del state[key]["value"]  # Checked against the sample clock above.
            for k in ("actions", "focused", "pressHandled", "railPt"):
                if k in frame:
                    state[key][k] = frame[k]
    require(sum(c["checked"] for c in cases) == record["checked"], "suite checks")
    identity = dict(input=record["input"], build=record["build"], settings=settings,
                    cases=len(cases), checks=record["checked"], frames=len(images))
    return identity, state, images, glides


def compare(base, images):
    groups = {"initial": [], "final": [], "intermediate": []}
    for key in base:
        stage = key.rsplit("/", 1)[1]
        groups.get(stage, groups["intermediate"]).append(key)
    result = {}
    for phase, keys in groups.items():
        changed = [k for k in keys if base[k] != images[k]]
        result[phase] = dict(matched=len(keys) - len(changed), different=len(changed))
        if changed and phase != "intermediate":
            result[phase]["differences"] = changed
    return result


def main():
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    reference, samples, pairs = None, [], []
    for order in ((1, 4), (4, 1)):
        captures = {}
        for jobs in order:
            start = time.monotonic()
            raw = subprocess.check_output([*COMMAND, str(jobs)], cwd=ROOT)
            wall = round(1000 * (time.monotonic() - start), 2)
            record = json.loads(raw)
            identity, state, captures[jobs], glides = inspect(record, jobs)
            if reference is None:
                reference = identity, state
            require(identity == reference[0], "inputs, build, settings or counts changed")
            require(list(state) == list(reference[1]), "checkpoint order changed")
            for key in state:
                require(json.dumps(state[key], sort_keys=True) == json.dumps(reference[1][key], sort_keys=True),
                        key + " state changed")
            sample = {k: record[k] for k in ("jobs", "lockMs", "prepareMs", "buildMs", "replayMs", "elapsedMs")}
            samples.append(dict(sample, wallMs=wall, cliOverheadMs=round(wall - record["elapsedMs"], 2),
                                glides=glides))
        pairs.append(compare(captures[1], captures[4]))
    print(json.dumps(dict(revision=revision, command=" ".join(COMMAND) + " N", **identity,
                          samples=samples, pairedImageHashes=pairs), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
