#!/usr/bin/env python3
"""Summarize two completed scripts/compare-touch --tab-turns captures."""
import argparse
import json
from pathlib import Path
import re

LABELS = ["Map", "Destinations", "Pins"]
# Keep the order in scripts/compare-touch. Cross-check every name against
# the XCTest page log before assigning it a numbered contact file.
SWEEPS = [f"{speed}-{side}" for speed in ("sweep", "flick", "medium", "repeat", "fast")
          for side in ("forward", "back")]
TURNS = "turn-home turn-middle turn-right turn-end turn-center turn-left continue-right continue-left".split()
NAMES = ("tap hold forward return last right-edge first left-edge before-crossing after-crossing "
         "reverse-near reverse-far forward-near forward-far reset-map").split() + SWEEPS + [
         "press-next", "press-back", "press-last", "press-first"] + TURNS


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def selection(point):
    value = point["bindings"]["selection"]
    require(type(value) is int and value in (0, 1, 2), "invalid tab index")
    return value


def clock(points, full=True):
    require(not full or (points and points[-1]["elapsed"] >= .4), "incomplete motion probe")
    require(all(a["elapsed"] < b["elapsed"] for a, b in zip(points, points[1:])), "motion order")
    return list(map(selection, points))


def summarize(root, mode, platform):
    folder = root / mode
    log = (root / f"{mode}-tests.log").read_text()
    require("TEST EXECUTE SUCCEEDED" in log and f"testTabTurns{mode.title()}]' passed" in log,
            "missing successful tab-turn XCTest")
    pages = re.findall(r"^Tab result (\S+) Current (\w+)$", log, re.M)
    require([name for name, page in pages] == NAMES, "unexpected gesture order")
    targets = re.findall(r"^Tab target (\w+) \(([\d., ]+)\)$", log, re.M)
    require([label for label, _ in targets] == LABELS, "unexpected targets")
    rects = [list(map(float, rect.split(","))) for label, rect in targets]
    c = json.loads((folder / "conditions.json").read_bytes())
    require(c["platform"] == platform and c["os"].startswith("Version 27.")
            and c["height"] > c["width"] and c["releaseProbe"]
            and c["fixture"] == "tabs" and c["backdrop"] == mode
            and all(c[f"tab{probe}Probe"] for probe in ("Turn", "Press", "Release", "Position", "Direction", "Sweep"))
            and not c["reduceMotion"] and not c["reduceTransparency"], "fixture mismatch")
    require(len(list(folder.glob("gesture-*.json"))) == len(NAMES), "incomplete contact set")
    totals = dict(contacts=len(NAMES), contactSamples=0, moveSamples=0, boundMoveSamples=0,
                  pressReadings=0, releaseReadings=0, drags=0, changedBeforeUp=0,
                  changedAtUp=0, changedAfterUp=0, finalDiffersFromDown=0, finalDiffersFromUp=0)
    retained, results, ys, last = [], [], set(), 0
    for i, (name, page) in enumerate(pages, 1):
        points = json.loads((folder / f"gesture-{i}.json").read_bytes())
        start, end = points[0], points[-1]
        moves = points[1:-1]
        require(start["phase"] == "down" and end["phase"] == "up"
                and all(p["phase"] == "move" for p in moves), name)
        # Only the last point in a coalesced packet carries a binding.
        # The stationary probe stops at the first move.
        bound = [selection(p) for p in moves if "bindings" in p]
        press = clock(start.get("pressMotion", []), name == "hold" or name.startswith("press-"))
        release = clock(end["releaseMotion"])
        initial, up, final = selection(start), selection(end), release[-1]
        before = [initial, *press, *bound]
        require(last == initial and LABELS[final] == page, name + " page or continuity mismatch")
        dx = end["x"] - start["x"]
        if name in ("forward", "return"):
            require(moves, name)
        if name in TURNS:
            require(abs(dx) > 45 and bound and all(v == initial for v in bound), name)
        if name in SWEEPS:
            require(bound and dx * (1 if name.endswith("-forward") else -1) > 140
                    and "afterRelease" in end, name)
        if name.endswith(("-crossing", "-near", "-far")):
            require(moves and end["seconds"] - moves[-1]["seconds"] >= .4
                    and dx * (-1 if name.startswith("reverse-") else 1) > 15, name)
        if name.endswith("-edge"):
            require(moves and dx * (1 if name == "right-edge" else -1) >= 45, name)
        ys.update(p["y"] for p in points)
        totals["contactSamples"] += len(points)
        totals["moveSamples"] += len(moves)
        totals["boundMoveSamples"] += len(bound)
        totals["pressReadings"] += len(press)
        totals["releaseReadings"] += len(release)
        totals["drags"] += bool(moves)
        totals["changedBeforeUp"] += any(v != initial for v in before)
        totals["changedAtUp"] += up != before[-1]
        totals["changedAfterUp"] += any(v != up for v in release)
        totals["finalDiffersFromDown"] += final != initial
        totals["finalDiffersFromUp"] += final != up
        if moves and initial == final:
            retained.append(name)
        results.append(final)
        last = final
    return dict(conditions={key: c[key] for key in ("device", "platform", "os", "width", "height",
                "scale", "backdrop", "increaseContrast", "reduceMotion", "reduceTransparency")},
                targetRectsPt=rects, contactYRangePt=[min(ys), max(ys)], **totals,
                dragsRetainingSelection=retained, finalSelection=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iPhone", type=Path)
    parser.add_argument("iPad", type=Path)
    args = parser.parse_args()
    result = dict(fixture="SwiftUI TabView, portrait simulator, XCTest --tab-turns",
                  labels=LABELS, gestures=NAMES, runs={})
    for family, platform in (("iPhone", "iOS"), ("iPad", "iPadOS")):
        result["runs"][family] = {}
        for mode in ("light", "dark"):
            try:
                result["runs"][family][mode] = summarize(getattr(args, family), mode, platform)
            except (OSError, KeyError, IndexError, TypeError, ValueError) as error:
                reason = str(error) if type(error) is ValueError else "missing or invalid fixture data"
                raise SystemExit(f"{family} {mode} — {reason}") from None
    result["limits"] = [
        "Counts refer to gestures. Contact samples include coalesced points. Only delivered packet ends carry bindings.",
        "Changes at up compare the lift reading with the last sampled selection before lift. Final uses the last release reading at or beyond 400 ms, checked against the XCTest page.",
        "Retaining a selection includes deliberate returns and edge pulls. It does not establish that a drag was ignored.",
        "No optical comparison, physical touch timing or display cadence was measured."
    ]
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
