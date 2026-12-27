#!/usr/bin/env python3
"""Check the archived Mac inspector receipts and PNGs without running GPUI."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import runpy
import struct

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "evidence/macos/inspection"
ARCHIVES = [BASE / name / "replays.json" for name in ("controls", "contacts", "selection", "momentum", "handoff")]
ARCHIVES.extend(BASE / "handoff" / name / "replays.json" for name in ("switch", "edge", "midpoint"))
SWITCH = {"native/soundings": {"touch-short", "touch-short-return", "touch-short-left"}}
MIDPOINT = {"native/soundings": {"touch-short-tie", "touch-short-tie-left"}}
EDGE = {"native/timeline": {"pickup-inside", "pickup-edge"}}
CONTACTS = {"native/command": {"lost-burst"},
            "native/strength": {"restart-inside", "restart-outside", "touch-far", "touch-reverse",
                                "touch-cancel", "touch-retry"},
            "native/soundings": {"touch-on", "touch-reverse", "touch-cancel", "touch-retry"}}
SELECTION = {"native/check": {"click", "key-toggle", "touch-tap", "lost-burst", "restart-outside"},
             "native/range": {"restart-outside"}}
GLIDES = {"fast-right", "fast-left", "slow-right", "slow-left"}
TIMELINE = {"native/timeline": GLIDES | {"precise", "stepped", "reduced", "rail", "cancel", "return",
                                        "regrip", "keyboard", "escape", "correction", "deactivate", "resize"}}
HANDOFF = {"native/timeline": {"pickup", "pickup-return", "glide-regrip", "glide-keyboard",
                               "glide-correction", "glide-escape", "glide-disable", "glide-resize",
                               "glide-deactivate", "glide-reduced"}}
REGRESSIONS = {"native/views": ("release", 1), "native/range": ("cancel", 2)}
# Preserve the scope of this study even when the live catalog grows.
SCENARIOS = {"native/scroll": 3, "native/range": 8, "native/command": 6,
             "native/tabs": 4, "native/views": 10, "native/strength": 2, "native/soundings": 3}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fingerprints(batch):
    for key in ("input", "build"):
        require(re.fullmatch(r"[0-9a-f]{64}", batch[key]), f"invalid {key} fingerprint")


def verify_batch(batch, before, cases, previously_passed=()):
    # The later studies preserve source and build IDs for each original failure.
    individual = before and cases is not None
    if not individual:
        fingerprints(batch)
    scenes = batch["scenes"]
    if not before and cases is not None:
        require({k: set(v["scenarios"]) for k, v in scenes.items()} == cases,
                "incomplete archived scenario set")
    elif not before:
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
            if individual:
                fingerprints(report)
            name = f"{scene}/{scenario}"
            failed = before and name not in previously_passed
            require(report["status"] == ("failed" if failed else "passed")
                    and bool(report["failures"]) == failed, f"{name} status")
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


def compare_interrupted(before, after, regressions):
    originals = {(scene, name): trace for scene, entry in before.items()
                 for name, trace in entry["scenarios"].items()}
    require(originals.keys() == regressions.keys(), "unexpected original failure set")
    for (scene, name), (stage, wrong, fixed, final) in regressions.items():
        old = originals[scene, name]
        a = old["checkpoints"]
        b = after[scene]["scenarios"][name]["checkpoints"]
        require([(p["stage"], p["input"]) for p in a] == [(p["stage"], p["input"]) for p in b]
                and a[0]["image"] == b[0]["image"], f"{name} mismatched inputs")
        index = [p["stage"] for p in a].index(stage)
        require(a[index]["image"] != b[index]["image"], f"{name} missing visual correction")
        require({stage + ".value", stage + ".changes"} <= {f["check"] for f in old["failures"]},
                f"{name} missing original failure")
        for frame, expected in ((a[index], wrong), (b[index], fixed), (b[-1], final)):
            require((frame["value"], frame["changes"]) == expected, f"{name} interaction")


def verify_selection(before, after):
    compare_interrupted(before, after, {
        ("native/check", "lost-burst"): ("lost", (True, 1), (False, 0), (True, 1)),
        ("native/check", "restart-outside"): ("lost", (True, 1), (False, 0), (True, 1)),
        ("native/range", "restart-outside"): ("lost", (2, 1), (0, 0), (2, 1)),
    })
    for name in ("lost-burst", "restart-outside"):
        frames = after["native/check"]["scenarios"][name]["checkpoints"]
        route = ["handled"] if name == "lost-burst" else ["handled", "background"]
        require(frames[1]["pressRoute"] == route, f"{name} incorrect hit targets")


def verify_contacts(before, after):
    # The slider eventually reached 25 even before the fix. Compare the
    # second hold, where the old press prevented it from following the click.
    compare_interrupted(before, after, {
        ("native/command", "lost-burst"): ("lost", (1, 1), (0, 0), (1, 1)),
        ("native/strength", "restart-inside"): ("second-hold", (50, 0), (25, 1), (25, 1)),
    })
    for scene, final in (("native/strength", (25, 4)), ("native/soundings", (True, 1))):
        frames = after[scene]["scenarios"]["touch-retry"]["checkpoints"]
        steps = {f["stage"]: f for f in frames}
        require(steps["rollback"]["image"] == frames[0]["image"]
                and "drag-cancelled" in steps["release"]["actions"]
                and "drag-ended" in steps["commit"]["actions"]
                and (frames[-1]["value"], frames[-1]["changes"]) == final,
                f"{scene} cancel and retry")


def verify_timeline(name, frames):
    """Verify the synthetic sample clock, live edit ownership and resting cap."""
    steps = {p["stage"]: p for p in frames}
    sign = -1 if name.endswith("-left") else 1
    slow = name.startswith("slow-")
    end_ms = 1665 if slow else 1533
    lift = 0.7 if name == "stepped" else 0.5 + sign * 43 / 252
    final, count = lift, 2
    expected = []

    def step(stage, event, value, changes, edits=2, actions=()):
        expected.append(stage)
        p = steps[stage]
        rail = 180 if name == "resize" and stage in ("resize", "final") else 252
        require(p["input"] == event and p.get("actions", []) == list(actions)
                and p["railPt"] == rail and p["simulatedActive"] is (stage != "deactivate")
                and p["changes"] == changes and abs(p["value"] - value) < 1e-6
                and p["edits"] == [True, False, True, False][:edits]
                and all(type(edit) is bool for edit in p["edits"]), f"{name} {stage} timeline")
        if stage in ("lift", "glide"):
            centers = [lens["x"] + lens["width"] / 2 for lens in p["lenses"]]
            require(not centers or (len(centers) == 1 and abs(centers[0] - (54 + value * 252)) < 0.5),
                    f"{name} {stage} thumb position")

    def contact(stage, phase, x, ms, value, changes, edits, finger=1):
        actions = {"down": ["begin"], "move": ["drag-moved"], "up": ["drag-ended"],
                   "cancel": ["drag-cancelled"]}[phase]
        if stage in ("drag", "drag-again"):
            actions.insert(0, "drag-started")
        args = dict(id=finger, phase=phase, x=x, y=100, timestampMs=ms)
        step(stage, dict(kind="contact", args=args), value, changes, edits, actions)

    step("initial", dict(kind="initial"), 0.5, 0, 0)
    contact("press", "down", 130 if name == "rail" else 180, 1000, 0.5, 0, 0)
    contact("drag", "move", 180 + sign * 33, 1500, 0.6 if name == "stepped" else 0.5 + sign * 33 / 252, 1, 1)
    contact("move", "move", 180 + sign * 43, end_ms, lift, 2, 1)
    if name == "cancel":
        final, count = 0.5, 3
        contact("cancel", "cancel", 223, end_ms, final, count, 2)
    elif name == "return":
        final, count = 0.5, 3
        contact("reverse", "move", 180, end_ms + 33, final, count, 1)
        contact("lift", "up", 180, end_ms + 33, final, count, 2)
    else:
        finished = name in ("precise", "stepped", "reduced", "rail")
        contact("lift", "up", 180 + sign * 43, end_ms, lift, 2, 2 if finished else 1)
    if name in GLIDES:
        # Require a captured intermediate sample even if a busy machine
        # could legitimately skip straight to the settled value in a live run.
        sample = steps["glide"]
        travel = sign * (sample["value"] - lift) * 252
        require(100 <= sample["glideMs"] <= sample["glideObservedMs"] < 450
                and 0 < travel < (5 if slow else 20.001), f"{name} missed glide")
        step("glide", dict(kind="wait-ms", args=100), sample["value"], 3, 1)
        final, count = (lift if slow else 0.5 + sign * 0.25), 4
    elif name == "regrip":
        contact("regrip", "down", 223, 1600, lift, 2, 2, 2)
        contact("drag-again", "move", 180, 1690, 0.5, 3, 3, 2)
        contact("abort", "cancel", 180, 1700, lift, 4, 4, 2)
        count = 4
    elif name == "keyboard":
        final, count = lift + 0.01, 3
        step("key", dict(kind="arrow-right"), final, count)
        require(steps["key"]["focused"] is True, "timeline keyboard focus")
    elif name == "escape":
        final, count = 0.5, 3
        step("escape", dict(kind="escape"), final, count)
    elif name == "correction":
        final = 0.25
        step("correct", dict(kind="set-percent", args=25), final, count)
    elif name == "resize":
        step("resize", dict(kind="resize", args=180), final, count)
    elif name == "deactivate":
        for stage in ("deactivate", "reactivate"):
            step(stage, dict(kind=stage), final, count)
    step("final", dict(kind="wait-ms", args=500), final, count, 4 if name == "regrip" else 2)
    x = round(180 + (final - 0.5) * steps["final"]["railPt"])
    regions = {"originCap": {"bounds": [177, 94, 183, 96], "changed": x != 180}}
    if x != 180:
        regions["settledCap"] = {"bounds": [x - 3, 94, x + 3, 96], "changed": True}
    require(list(steps) == expected and not steps["final"]["lenses"]
            and steps["final"]["regions"] == regions, f"{name} stages or resting cap")


def verify_handoff(name, frames, timeline_glide):
    """Check the archived predictions independently of the recorded pass flags."""
    steps = {p["stage"]: p for p in frames}
    pickup = name.startswith("pickup")
    if name == "pickup-return":
        require(list(steps) == ["initial", "press", "drag", "move", "reverse", "lift", "final"]
                and frames[0]["image"] == frames[-1]["image"], "pickup did not return")
    elif name == "pickup-edge":
        require(list(steps) == ["initial", "press", "drag", "move", "lift", "final"]
                and steps["move"]["value"] == steps["lift"]["value"] == steps["final"]["value"],
                "rail grip must stop at lift")
    else:
        # The benchmark brackets the analytic spring sample using the event
        # clock and checks each takeover against that published fraction.
        timeline_glide(name, frames)

    def contact(phase, x, ms, finger=1):
        return dict(kind="contact", args=dict(id=finger, phase=phase, x=x, y=100, timestampMs=ms))

    # The edge pair differs only at down. Both subsequent moves and the
    # release share the same logical coordinates and timestamps.
    edge_pair = name in EDGE["native/timeline"]
    offset = 9 if edge_pair else 4 if pickup else 0
    down = 190 if name == "pickup-edge" else 180 + offset
    inputs = {
        "initial": dict(kind="initial"), "press": contact("down", down, 1000),
        "drag": contact("move", 213 + offset, 1500), "move": contact("move", 223 + offset, 1533),
        "reverse": contact("move", 184, 1566), "lift": contact("up", 223 + offset, 1533),
        "glide": dict(kind="wait-ms", args=100), "handoff": dict(kind="wait-ms", args=16),
        "drag-again": contact("move", 180, 1790, 2), "abort": contact("cancel", 180, 1800, 2),
        "key": dict(kind="arrow-right"), "correct": dict(kind="set-percent", args=25),
        "escape": dict(kind="escape"), "disable": dict(kind="disable"), "reduce": dict(kind="reduce-motion"),
        "deactivate": dict(kind="deactivate"), "reactivate": dict(kind="reactivate"),
        "resize": dict(kind="resize", args=180), "final": dict(kind="wait-ms", args=500),
    }
    if name == "pickup-return":
        inputs["lift"] = contact("up", 184, 1566)
    elif name == "glide-regrip":
        inputs["regrip"] = contact("down", math.floor(54.5 + steps["glide"]["value"] * 252), 1700, 2)
    actions = {"press": ["begin"], "drag": ["drag-started", "drag-moved"], "move": ["drag-moved"],
               "reverse": ["drag-moved"], "lift": ["drag-ended"], "regrip": ["begin"],
               "drag-again": ["drag-started", "drag-moved"], "abort": ["drag-cancelled"]}
    drag = 42 if name == "pickup-edge" else 23 if pickup else 33
    fixed = {"initial": (0, 0, []), "press": (0, 0, []), "drag": (drag, 1, [True]),
             "move": (drag + 10, 2, [True]), "lift": (drag + 10, 2, [True])}
    if name == "pickup-return":
        fixed.update(reverse=(0, 3, [True]), lift=(0, 3, [True, False]), final=(0, 3, [True, False]))
    elif name == "pickup-edge":
        fixed.update(lift=(52, 2, [True, False]), final=(52, 2, [True, False]))
    elif name in ("pickup", "pickup-inside"):
        fixed["final"] = (53, 4, [True, False])
    for p in frames:
        stage = p["stage"]
        predicted = p["expected"]
        value, rail = p["value"], p["railPt"]
        center = 180 + rail * (value - .5)
        require(p["input"] == inputs[stage] and p.get("actions", []) == actions.get(stage, [])
                and p["changes"] == predicted["changes"] and abs(p["capCenterPt"] - center) <= .75
                and p["differentFromInitial"] == (p["image"] != frames[0]["image"]),
                f"{name} {stage} contact or cap")
        if stage in fixed:
            distance, changes, edits = fixed[stage]
            require(rail == 252 and abs(center - 180 - distance) < .001
                    and p["changes"] == changes and p["edits"] == edits, f"{name} {stage} pickup")
        if stage == "glide":
            def bound(ms, tolerance):
                t = ms / 1000
                omega = math.tau / .35
                distance = 20 + ((.25 * 10 / .033 - omega * 20) * t - 20) * math.exp(-omega * t)
                return steps["lift"]["value"] + (distance + tolerance) / 252

            bounds = [bound(p["glideMs"], -.001), bound(min(450, p["atMs"] - steps["move"]["atMs"]), .001)]
            require(len(predicted["valueRange"]) == len(predicted["capCenterRangePt"]) == 2
                    and all(abs(x - v) < 1e-12 and abs(c - (54 + 252 * v)) < 1e-9
                            for x, c, v in zip(predicted["valueRange"], predicted["capCenterRangePt"], bounds)),
                    f"{name} glide interval")
        else:
            require(abs(predicted["value"] - value) < 1e-12 and abs(predicted["capCenterPt"] - center) < 1e-9,
                    f"{name} {stage} prediction")
    final = frames[-1]
    x = math.floor(180.5 + final["railPt"] * (final["value"] - .5))
    regions = {"originCap": {"bounds": [177, 94, 183, 96], "changed": x != 180}}
    if x != 180:
        regions["settledCap"] = {"bounds": [x - 3, 94, x + 3, 96], "changed": True}
    require(not final["lenses"] and final["regions"] == regions, f"{name} resting cap")


def verify_switch(before, after, cases):
    """Both suites replay the same short strokes on the same two switch states."""
    scene = "native/soundings"
    require(before["input"] != after["input"] and before["build"] != after["build"],
            "switch study needs distinct revisions")
    require(before["scenes"][scene]["scenarios"].keys() == cases[scene], "missing original strokes")
    traces = after["scenes"][scene]["scenarios"]
    midpoint = cases == MIDPOINT
    right = "touch-short-tie" if midpoint else "touch-short"
    resting = {False: traces[right]["checkpoints"][0]["image"],
               True: traces[right + "-left"]["checkpoints"][0]["image"]}
    require(resting[False] != resting[True], "identical off and on states")
    for name in cases[scene]:
        on = name.endswith("-left")
        reverse = name == "touch-short-return"
        down = 192 if on else 168
        distance = 9 if midpoint else 10
        near = down - distance if on else down + distance
        origin, target = (189, 171) if on else (171, 189)

        def contact(phase, x):
            return dict(kind="contact", args=dict(id=1, phase=phase, x=x, y=100))

        wait = dict(kind="wait-ms", args=500)
        inputs = {"initial": dict(kind="initial"), "press": contact("down", down), "hold": wait,
                  "drag": contact("move", near), "preview": wait}
        if reverse:
            inputs["reverse"] = contact("move", down)
            inputs["return"] = wait
        inputs.update(release=contact("up", down if reverse else near), final=dict(kind="wait-ms", args=520))
        actions = {"press": ["begin"], "drag": ["drag-started", "drag-moved"],
                   "reverse": ["drag-moved"], "release": ["drag-ended"]}
        failures = {"preview.thumbCenter": (True, False), "preview.travel": (True, False)}
        if name == "touch-short-tie":
            # The original equality rule already moved an off switch right.
            failures = {}
        elif reverse:
            failures["return.travel"] = (True, False)
        else:
            for stage in ("release", "final"):
                failures[stage + ".value"] = (not on, on)
                failures[stage + ".changes"] = (1, 0)
            failures["final.finalPixelsChanged"] = (True, False)
        old = before["scenes"][scene]["scenarios"][name]
        new = traces[name]
        require(len(old["failures"]) == len(failures)
                and {f["check"]: (f["expected"], f["actual"]) for f in old["failures"]} == failures,
                f"{name} original failure details")
        for fixed, report in ((not failures, old), (True, new)):
            steps = {p["stage"]: p for p in report["checkpoints"]}
            require(list(steps) == list(inputs) and not steps["initial"]["lenses"]
                    and not steps["final"]["lenses"], f"{name} stages or resting lenses")
            press, = steps["press"]["lenses"]
            require(press["x"] <= down <= press["x"] + press["width"]
                    and press["y"] <= 100 <= press["y"] + press["height"], f"{name} thumb grip")
            if midpoint:
                require(origin + near - down == 180
                        and abs(press["x"] + press["width"] / 2 - origin) < .001,
                        f"{name} missing midpoint grip")
            for stage, p in steps.items():
                commit = fixed and not reverse and stage in ("release", "final")
                require(p["input"] == inputs[stage] and p.get("actions", []) == actions.get(stage, [])
                        and p["simulatedActive"] is True and p["value"] is (on != commit)
                        and p["changes"] == int(commit)
                        and p["differentFromInitial"] == (p["image"] != steps["initial"]["image"]),
                        f"{name} {stage} gesture or callback")
                if stage in ("hold", "preview", "return"):
                    lens, = p["lenses"]
                    center = target if fixed and stage == "preview" else origin
                    require(p["expectedCenter"] == (target if stage == "preview" else origin)
                            and p["centerTolerance"] == 1 and abs(lens["x"] + lens["width"] / 2 - center) <= 1,
                            f"{name} {stage} lens")
            require((steps["preview"]["image"] != steps["hold"]["image"]) == fixed
                    and (not reverse or (steps["return"]["image"] != steps["preview"]["image"]) == fixed)
                    and steps["initial"]["image"] == resting[on]
                    and steps["final"]["image"] == resting[on != (fixed and not reverse)],
                    f"{name} preview and release pixels")
        require(old["checkpoints"][2]["image"] == new["checkpoints"][2]["image"],
                f"{name} different starting grip")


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
    if "before" not in doc:
        # This is a new fixture with no recorded original failure.
        require(not settings["reducedMotion"], "timeline needs moving controls")
        reports = doc["after"]["scenes"]["native/timeline"]["scenarios"]
        if "pickup" in reports or "pickup-edge" in reports:
            cases = EDGE if "pickup-edge" in reports else HANDOFF
            used = verify_batch(doc["after"], False, cases)
            benchmark = runpy.run_path(str(ROOT / "scripts/measure-inspect-suite.py"))
            for name, report in reports.items():
                verify_handoff(name, report["checkpoints"], benchmark["timeline_glide"])
            if cases == EDGE:
                rail = reports["pickup-edge"]["checkpoints"]
                grip = reports["pickup-inside"]["checkpoints"]
                require(rail[0]["image"] == grip[0]["image"] and rail[-1]["image"] != grip[-1]["image"]
                        and all(p["simulatedActive"] is True for p in rail + grip),
                        "edge scenarios need matching starts and distinct landings")
        else:
            used = verify_batch(doc["after"], False, TIMELINE)
            for name, report in reports.items():
                verify_timeline(name, report["checkpoints"])
        originals = 0
    elif set(doc["before"]["scenes"]) == {"native/soundings"}:
        midpoint = "touch-short-tie" in doc["after"]["scenes"]["native/soundings"]["scenarios"]
        cases = MIDPOINT if midpoint else SWITCH
        passing = {"native/soundings/touch-short-tie"} if midpoint else set()
        used = verify_batch(doc["before"], True, None, passing) | verify_batch(doc["after"], False, cases)
        verify_switch(doc["before"], doc["after"], cases)
        originals = doc["before"]["totals"]["scenarios"] - len(passing)
    else:
        if "native/check" in doc["before"]["scenes"]:
            cases, compare = SELECTION, verify_selection
        elif "native/command" in doc["before"]["scenes"]:
            cases, compare = CONTACTS, verify_contacts
        else:
            cases, compare = None, verify_regressions
        used = verify_batch(doc["before"], True, cases) | verify_batch(doc["after"], False, cases)
        compare(doc["before"]["scenes"], doc["after"]["scenes"])
        originals = doc["before"]["totals"]["scenarios"]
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
    noun = "failure" if originals == 1 else "failures"
    print(f"Verified {totals['scenarios']} passing scenarios, {totals['checks']} checks, "
          f"{originals} original {noun} and {len(used)} PNGs.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", nargs="*", type=Path)
    try:
        for path in parser.parse_args().archive or ARCHIVES:
            verify(path)
    except (OSError, KeyError, ValueError, TypeError, AttributeError, struct.error) as error:
        raise SystemExit(f"Invalid inspection archive — {error}") from None
