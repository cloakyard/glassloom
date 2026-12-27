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
MAC = runpy.run_path(str(ROOT / "scripts/inspect-macos.py"))
CATALOG = MAC["CATALOG"]
CASES = [(scene, name) for scene, entry in CATALOG.items() for name in entry["scenarios"]]
TAKEOVERS = {
    "glide-regrip": ["regrip", "handoff", "drag-again", "abort", "final"],
    "glide-keyboard": ["key", "handoff", "final"],
    "glide-correction": ["correct", "handoff", "final"],
    "glide-escape": ["escape", "handoff", "final"],
    "glide-disable": ["disable", "handoff", "final"],
    "glide-resize": ["resize", "handoff", "final"],
    "glide-deactivate": ["deactivate", "handoff", "reactivate", "final"],
    "glide-reduced": ["reduce", "handoff", "final"],
}
GLIDES = {"fast-right", "fast-left", "slow-right", "slow-left", "pickup", "pickup-inside"} | TAKEOVERS.keys()
SAMPLED_DESTINATIONS = TAKEOVERS.keys() - {"glide-correction", "glide-escape"}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def timeline_glide(scenario, frames):
    require([p["stage"] for p in frames] == ["initial", "press", "drag", "move", "lift", "glide"]
            + TAKEOVERS.get(scenario, ["final"]),
            scenario + " glide order")
    move, lift, glide = frames[3:6]
    final = frames[-1]
    # A skipped animation has fewer callbacks. It cannot stand in for an
    # active glide in a timed comparison, even if it landed correctly.
    elapsed = glide["glideMs"]
    require(100 <= elapsed < 450 and glide["edits"] == [True] and glide["changes"] == 3
            and lift["edits"] == [True] and lift["changes"] == 2,
            scenario + " missed active glide")
    # The 10 pt move takes 33 or 165 ms. Fast strokes project 30 pt,
    # including the 10 pt already displayed. Slow strokes return to lift.
    slow = scenario.startswith("slow-")
    target = 0 if slow else 20
    launch = 10 / .165 if slow else .25 * 10 / .033
    omega = math.tau / (.45 if slow else .35)

    def distance(ms):
        t = ms / 1000
        return target + ((launch - omega * target) * t - target) * math.exp(-omega * t)

    # glideMs is taken after dispatching lift and before the sample paint.
    # The preceding move and completed glide bracket both operations.
    # Both curves are monotone after 100 ms. Allow f32 rail rounding.
    receipt_span = glide["atMs"] - move["atMs"]
    observed = glide["glideObservedMs"]
    require(glide["railPt"] == 252 and elapsed <= observed <= receipt_span, scenario + " paint clock")
    upper = min(450, receipt_span)
    require(elapsed <= upper, scenario + " glide clock")
    low, high = sorted((distance(elapsed), distance(upper)))
    direction = -1 if scenario.endswith("-left") else 1
    travel = direction * (glide["value"] - lift["value"]) * 252
    require(low - .001 <= travel <= high + .001, scenario + " glide travel")
    result = dict(scenario=scenario, glideMs=elapsed, glideObservedMs=observed,
                  value=glide["value"], travelPt=travel)
    if scenario in TAKEOVERS:
        result["handoff"] = timeline_handoff(scenario, glide["value"], frames[6:])
    else:
        require(final["edits"] == [True, False] and final["changes"] == 4
                and abs((final["value"] - lift["value"]) * 252 - direction * target) < .001,
                scenario + " landing")
    return result


def timeline_handoff(scenario, sample, frames):
    """Only the published fraction and its dependent positions can vary between runs."""
    observed = {}
    regrip = scenario == "glide-regrip"
    for frame in frames:
        stage = frame["stage"]
        value, changes, edits = sample, 3, [True, False]
        if scenario == "glide-keyboard":
            value, changes = sample + .01, 4
        elif scenario == "glide-correction":
            value = .25
        elif scenario == "glide-escape":
            value, changes = .5, 4
        elif regrip and stage == "drag-again":
            value, changes, edits = .5, 4, [True, False, True]
        elif regrip and stage in ("abort", "final"):
            changes, edits = 5, [True, False] * 2
        if stage == "regrip":
            require(frame["input"]["args"]["x"] == math.floor(54.5 + sample * 252),
                    scenario + " wrong grip position")
        rail = 180 if scenario == "glide-resize" else 252
        require(frame["railPt"] == rail and frame["value"] == value
                and frame["changes"] == changes and frame["edits"] == edits
                and frame["disabled"] == (scenario == "glide-disable")
                and frame["reduceMotion"] == (scenario == "glide-reduced")
                and frame["simulatedActive"] == (scenario != "glide-deactivate" or stage in ("reactivate", "final"))
                and abs(frame["capCenterPt"] - (180 + (value - .5) * rail)) <= .75,
                f"{scenario} {stage} takeover")
        observed[stage] = dict(value=frame["value"], capCenterPt=frame["capCenterPt"])
    return observed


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
        width, height = {"native/studio": (980, 640), "native/library": (680, 400)}.get(scene, (360, 200))
        expected = dict(settings, viewport=dict(width=width, height=height))
        require(case["status"] == "passed" and not case["failures"] and case["settings"] == expected, label)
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
            viewport = MAC["frame_viewport"](scene, case["settings"], frame, scenario)
            size = (viewport["width"], viewport["height"])
            require((image["width"], image["height"]) ==
                    tuple(n * settings["scale"] for n in size), key + " size")
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            require(digest == image["sha256"], key + " hash")
            images[key] = digest
            specific = ("window", "windows", "viewport") if scene == "native/library" else ("changes",)
            state[key] = {k: frame[k] for k in ("stage", "input", "value", "checked", "simulatedActive", *specific)}
            if scene == "native/studio":
                for k in ("held", "rootFocused", "resetFocused", "inspector"):
                    state[key][k] = frame[k]
            if scene == "native/timeline":
                state[key]["edits"] = frame["edits"]
                if scenario in TAKEOVERS or scenario.startswith("pickup"):
                    center = 180 + (frame["value"] - .5) * frame["railPt"]
                    require(abs(frame["capCenterPt"] - center) <= .75, key + " cap position")
                if stage == "glide":
                    del state[key]["value"]  # Checked against the sample clock above.
                if moving and scenario in TAKEOVERS and stage in TAKEOVERS[scenario]:
                    # Preserve exact comparison of fixed destinations and
                    # every input except the live grip's checked x coordinate.
                    if scenario in SAMPLED_DESTINATIONS and stage != "drag-again":
                        del state[key]["value"]
                    if stage == "regrip":
                        event = frame["input"]
                        state[key]["input"] = dict(event, args=dict(event["args"], x="sample"))
            for k in ("actions", "focused", "pressHandled", "railPt", "disabled", "reduceMotion"):
                if k in frame:
                    state[key][k] = frame[k]
    require(sum(c["checked"] for c in cases) == record["checked"], "suite checks")
    identity = dict(input=record["input"], build=record["build"], settings=settings,
                    cases=len(cases), checks=record["checked"], frames=len(images))
    return identity, state, images, glides


def compare(base, images, reduced=False):
    groups = {"initial": [], "final": [], "intermediate": []}
    for key in base:
        stage = key.rsplit("/", 1)[1]
        if (not reduced and stage == "final" and key.startswith("native/timeline/")
                and key.split("/")[-2] in SAMPLED_DESTINATIONS):
            groups.setdefault("sampleDependentFinal", []).append(key)
            continue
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
        pairs.append(compare(captures[1], captures[4], identity["settings"]["reducedMotion"]))
    print(json.dumps(dict(revision=revision, command=" ".join(COMMAND) + " N", **identity,
                          samples=samples, pairedImageHashes=pairs), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
