#!/usr/bin/env python3
"""Export SwiftUI dispatch and display-link observations, or check a saved receipt."""
import argparse
from collections import Counter
import json
from pathlib import Path
import runpy

# Reuse the existing XCTest, continuity, travel and release-probe checks.
base = runpy.run_path(str(Path(__file__).with_name("summary-slider-momentum.py")))
ms = base["ms"]
DEVICES = {"iPhone": ("iOS", "iPhone18,3"), "iPad": ("iPadOS", "iPad15,7")}
STROKES = ["slider-forward", "slider-return", "slider-repeat-forward", "slider-repeat-return"]
COLUMNS = dict(contactColumns=["timestampMs", "deliveredMs", "xPt", "yPt", "fraction", "editing"],
               releaseColumns=["elapsedMs", "fraction", "editing"],
               beforeColumns=["observedMs", "fraction", "editing", "packetSize"],
               coalescedColumns=["contactIndex", "timestampMs", "xPt", "yPt"],
               frameColumns=["observedMs", "fraction", "editing"])


def require(ok, message):
    if not ok:
        raise ValueError(message)


def reading(p):
    return [ms(p["seconds"]), p["value"], p["editing"]]


def capture(root, family, mode):
    run = base["capture"](root, family, DEVICES[family][0], mode)
    for i, stroke in enumerate(run["strokes"], 9):
        path = root / mode / f'{i:02}-{stroke["name"]}.json'
        raw = json.loads(path.read_bytes())
        before, coalesced = [], []
        count = 0
        for p in raw:
            count += 1
            require(("beforeDispatch" in p) == ("delivered" in p), f"incomplete dispatch in {path.name}")
            if "delivered" in p:
                before.append([*reading(p["beforeDispatch"]), count])
                count = 0
            else:
                coalesced.append([len(before), ms(p["seconds"]), p["x"], p["y"]])
        up = raw[-1]
        frames = [reading(p) for p in up["sliderFrames"] if p["seconds"] >= up["delivered"] - .12]
        stroke.update(beforeDispatch=before, coalesced=coalesced, frames=frames)
    return run


def verify(doc):
    require(doc["schema"] == 1 and doc["railPt"] == 252
            and all(doc[k] == v for k, v in COLUMNS.items()), "unexpected slider schema")
    expected = {(family, mode) for family in DEVICES for mode in ("light", "dark")}
    counts = Counter()
    for run in doc["runs"]:
        family, mode = run["family"], run["appearance"]
        key = family, mode
        c = run["conditions"]
        require(key in expected and (c["platform"], c["device"]) == DEVICES[family]
                and c["backdrop"] == mode and c["os"].startswith("Version 27.3 ")
                and c["height"] > c["width"] and not any(c[k] for k in (
                    "reduceMotion", "reduceTransparency", "increaseContrast")), f"invalid conditions {key}")
        expected.remove(key)
        require([s["name"] for s in run["strokes"]] == STROKES, f"unexpected strokes {key}")
        prior = .25
        for i, s in enumerate(run["strokes"]):
            events, before, frames = s["contacts"], s["beforeDispatch"], s["frames"]
            name = f'{family} {mode} {s["name"]}'
            require(len(events) == len(before) >= 3 and events[0][0] == 0 and before[0][1] == prior
                    and s["requestedPtPerSecond"] == (120 if i < 2 else 320)
                    and abs(events[-1][2] - events[0][2] - (66 if i % 2 == 0 else -66)) <= 1, name)
            packets = Counter()
            for index, t, x, y in s["coalesced"]:
                require(0 < index < len(events) - 1 and events[index-1][0] <= t <= events[index][0], name)
                packets[index] += 1
            require(sum(packets.values()) == s["omittedPositions"], name)
            for j, (post, pre) in enumerate(zip(events, before)):
                require(len(pre) == 4 and len(post) == 6 and pre[3] == 1 + packets[j] and pre[0] <= post[1]
                        and (not j or (post[0] >= events[j-1][0] and pre[0] > events[j-1][1]))
                        and 0 <= post[4] <= 1 and type(post[5]) is bool, name)
            up = events[-1][1]
            require(len(frames) >= 2 and up - 120.001 <= frames[0][0] < up
                    and frames[-2][0] < up + 100 <= frames[-1][0] + .001
                    and all(a[0] < b[0] for a, b in zip(frames, frames[1:])), name + " callback coverage")
            for row in [*frames, *before, s["after100"], s["after600"]]:
                require(0 <= row[1] <= 1 and type(row[2]) is bool, name)
            last_edit, first_idle = s["editingEndWindowMs"]
            require(100 <= s["after100"][0] <= s["after600"][0] and s["after600"][0] >= 600
                    and 0 <= last_edit < first_idle <= s["after600"][0] and not s["after600"][2], name)
            prior = s["after600"][1]
            counts.update(strokes=1, delivered=len(events), coalesced=s["omittedPositions"], callbacks=len(frames),
                          moveDispatchChanges=sum(p[1] != q[4] for p, q in zip(before[1:-1], events[1:-1])),
                          betweenDispatchChanges=sum(p[4] != q[1] for p, q in zip(events, before[1:])),
                          groupedFinalMoves=int(before[-2][3] > 1),
                          changedBetweenMoveAndUp=int(events[-2][4] != before[-1][1]),
                          changedDuringUp=int(before[-1][1] != events[-1][4]))
    require(not expected, "missing device or appearance")
    return dict(counts)


def timing(doc):
    # Group by the observed binding only. The touch and host clocks can disagree.
    groups = {}
    for run in doc["runs"]:
        for s in run["strokes"]:
            move, up = s["contacts"][-2:]
            before = s["beforeDispatch"][-1]
            key = "changedBeforeUp" if before[1] != move[4] else "unchangedBeforeUp"
            callbacks = sum(move[1] <= t <= before[0] for t, _, _ in s["frames"])
            first = next((t - up[1] for t, v, _ in s["frames"] if t > up[1] and v != up[4]), None)
            groups.setdefault(key, []).append([up[0] - move[0], before[0] - move[1], callbacks, first])
    for key, rows in groups.items():
        summary = dict(strokes=len(rows))
        for name, values in zip(("touchGapMs", "hostGapMs", "callbacksBetween", "firstChangeMs"), zip(*rows)):
            if None not in values:
                summary[name] = [round(min(values), 3), round(max(values), 3)]
        groups[key] = summary
    return groups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", type=Path, nargs="*")
    parser.add_argument("--check", type=Path, help="validate a saved JSON receipt")
    args = parser.parse_args()
    if args.check and not args.paths:
        doc = json.loads(args.check.read_bytes())
        require(verify(doc) == doc["summary"], "summary mismatch")
        print(json.dumps(dict(**doc["summary"], timing=timing(doc)), indent=2))
    elif not args.check and len(args.paths) == 2:
        runs = [capture(root, family, mode) for family, root in zip(DEVICES, args.paths)
                for mode in ("light", "dark")]
        doc = dict(schema=1, fixture="SwiftUI XCTest --study, gestures 9–12", railPt=252, **COLUMNS, runs=runs)
        doc["summary"] = verify(doc)
        print(base["render"](doc), end="")
    else:
        parser.error("supply iPhone and iPad capture folders or --check FILE")


if __name__ == "__main__":
    main()
