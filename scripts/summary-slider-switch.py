#!/usr/bin/env python3
"""Summarize SwiftUI binding readings from two compare-touch --study captures."""
import argparse
import json
from pathlib import Path

# Gesture numbers and requested horizontal travel in TouchTests.study.
STROKES = [
    ("slider-forward", 66), ("slider-return", -66),
    ("slider-repeat-forward", 66), ("slider-repeat-return", -66),
    ("switch-on", 34), ("switch-off", -34), ("switch-short", 10), ("switch-tap", 0),
]


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def study(root, platform, mode, optics):
    folder = root / mode
    log = (root / f"{mode}-tests.log").read_text()
    require("TEST EXECUTE SUCCEEDED" in log and f"testStudy{mode.title()}]' passed" in log,
            "missing successful study XCTest")
    conditions = json.loads((folder / "conditions.json").read_bytes())
    require(conditions["platform"] == platform and conditions["os"].startswith("Version 27.")
            and conditions["backdrop"] == mode and conditions["fixture"] == "controls"
            and conditions["releaseProbe"] and conditions["height"] > conditions["width"]
            and not any(conditions[k] for k in ("reduceMotion", "reduceTransparency", "increaseContrast")),
            "unexpected fixture or accessibility settings")
    require(len(list(folder.glob("[0-9][0-9]-*.json"))) == 16, "incomplete gesture set")
    if optics:
        timeline = json.loads((folder / "timeline.json").read_bytes())
        require(timeline["scale"] == conditions["scale"], "unexpected recording scale")
    strokes = {}
    prior = {"slider": .25, "alerts": False}
    for i, (name, travel) in enumerate(STROKES, 9):
        file = folder / f"{i:02}-{name}.json"
        points = json.loads(file.read_bytes())
        down, up = points[0], points[-1]
        dx = up["x"] - down["x"]
        require(down["phase"] == "down" and up["phase"] == "up" and abs(dx - travel) <= 1
                and all(p["phase"] == "move" for p in points[1:-1]), name)
        # Coalesced positions have no independent binding observation.
        moves = [p for p in points[1:-1] if "bindings" in p]
        require(bool(moves) == bool(travel), name + " movement")
        slider = name.startswith("slider-")
        key = "slider" if slider else "alerts"
        probe = up["afterRelease"]
        require(probe["elapsed"] >= .1, name + " release probe")
        start, lift, after = [p["bindings"][key] for p in (down, up, probe)]
        require(start == prior[key], name + " discontinuous binding")
        values = [p["bindings"][key] for p in moves]
        entry = dict(travelPt=round(dx, 3), samples=len(points), deliveredMoves=len(moves),
                     changedDuringMoves=any(v != start for v in values), down=start,
                     lastMove=values[-1] if moves else None, lift=lift, afterRelease=after)
        if slider:
            release = up["releaseMotion"]
            require(probe in release and release[-1]["elapsed"] >= .6
                    and all(a["elapsed"] < b["elapsed"] for a, b in zip(release, release[1:]))
                    and not release[-1]["bindings"]["sliderEditing"], name + " release sequence")
            tail = [p["bindings"][key] for p in release]
            require(all(0 <= x <= 1 for x in [start, *values, lift, *tail]), name + " value range")
            first_dx = next((round(p["x"] - down["x"], 3) for p, value in zip(moves, values)
                             if value != start), None)
            entry.update(firstChangedMovePt=first_dx, editingAtLift=up["bindings"]["sliderEditing"],
                         lastRelease=tail[-1], afterLiftDelta=round(tail[-1] - lift, 6),
                         releaseReadings=len(tail), minRelease=min(tail), maxRelease=max(tail))
            prior[key] = tail[-1]
        else:
            require(all(type(x) is bool for x in [start, *values, lift, after]), name + " switch value")
            prior[key] = after
        if optics and (slider or name in ("switch-on", "switch-short")):
            trace = timeline["movieSeconds"][name]
            require(trace["file"] == file.name and trace["input"]["samples"] == len(points),
                    name + " mismatched movie")
            entry["heldSpacing"] = timeline["heldSpacing"].get(
                name, {"excluded": trace.get("excluded", "Missing held frame")})
        strokes[name] = entry
    keys = ("device", "platform", "os", "width", "height", "scale", "backdrop",
            "increaseContrast", "reduceMotion", "reduceTransparency")
    return dict(conditions={k: conditions[k] for k in keys}, strokes=strokes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iPhone", type=Path)
    parser.add_argument("iPad", type=Path)
    parser.add_argument("--optics", action="store_true", help="include sample-touch.py held stripe measurements")
    args = parser.parse_args()
    runs = {}
    for family, platform in (("iPhone", "iOS"), ("iPad", "iPadOS")):
        runs[family] = {}
        for mode in ("light", "dark"):
            try:
                runs[family][mode] = study(getattr(args, family), platform, mode, args.optics)
            except (OSError, KeyError, IndexError, TypeError, ValueError) as error:
                raise SystemExit(f"{family} {mode} — {error}") from None
    print(json.dumps(dict(fixture="SwiftUI portrait XCTest --study, contacts 9–16", runs=runs),
                     indent=2, allow_nan=False, ensure_ascii=False))


if __name__ == "__main__":
    main()
