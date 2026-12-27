#!/usr/bin/env python3
"""Export delivered SwiftUI slider events and binding probes from compare-touch --study."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy

# Share the XCTest, input sequence, binding continuity and fixture checks.
study = runpy.run_path(str(Path(__file__).with_name("summary-slider-switch.py")))["study"]


def ms(seconds):
    return round(seconds * 1000, 6)


def binding(p):
    state = p["bindings"]
    if type(state["sliderEditing"]) is not bool or not 0 <= state["slider"] <= 1:
        raise ValueError("invalid slider binding")
    return state["slider"], state["sliderEditing"]


def stroke(path, name, speed):
    points = json.loads(path.read_bytes())
    contacts = []
    for p in points:
        if ("bindings" in p) != ("delivered" in p) or ("delivered" not in p and p["phase"] != "move"):
            raise ValueError(f"{name} incomplete dispatch")
        # Only the final position in a packet has an independent observation.
        if "delivered" in p:
            contacts.append([ms(p["seconds"]), ms(p["delivered"]), p["x"], p["y"], *binding(p)])
    if (len(contacts) < 3 or contacts[0][0] != 0
            or any(a[0] > b[0] or a[1] >= b[1] for a, b in zip(contacts, contacts[1:]))):
        raise ValueError(f"{name} invalid contact order")
    sequence = points[-1]["releaseMotion"]
    first = next(p for p in sequence if p["elapsed"] >= .1)
    last = next(p for p in sequence if p["elapsed"] >= .6)
    if first != points[-1]["afterRelease"] or last != sequence[-1]:
        raise ValueError(f"{name} invalid release probes")
    # Keep the sampled transition bracket, without inferring a completion time.
    idle = next(i for i, p in enumerate(sequence) if not binding(p)[1])
    if any(binding(p)[1] for p in sequence[idle:]):
        raise ValueError(f"{name} unexpected return to editing")
    interval = [ms(sequence[idle - 1]["elapsed"]) if idle else 0, ms(sequence[idle]["elapsed"])]
    return dict(name=name, requestedPtPerSecond=speed, omittedPositions=len(points) - len(contacts),
                contacts=contacts, after100=[ms(first["elapsed"]), *binding(first)],
                after600=[ms(last["elapsed"]), *binding(last)], editingEndWindowMs=interval)


def capture(root, family, platform, appearance):
    run = study(root, platform, appearance, optics=False)
    conditions = run["conditions"]
    if not conditions["os"].startswith("Version 27.3 ") or not conditions["device"].startswith(family):
        raise ValueError("expected an OS 27.3 simulator")
    strokes = []
    for i, name in enumerate(run["strokes"], 9):
        if name.startswith("slider-"):
            path = root / appearance / f"{i:02}-{name}.json"
            strokes.append(stroke(path, name, 120 if i < 11 else 320))
    if len(strokes) != 4:
        raise ValueError("expected two slider pairs")
    return dict(family=family, appearance=appearance, conditions=conditions, strokes=strokes)


def packets(args, runs, traces):
    """Clip the last four delivered moves and lift when the final move grouped positions."""
    clips = []
    for run in runs:
        family, mode = run["family"], run["appearance"]
        for i, stroke in enumerate(run["strokes"], 9):
            name = stroke["name"]
            path = getattr(args, family) / mode / f"{i:02}-{name}.json"
            points = json.loads(path.read_bytes())
            # Each packet ends at the position with a dispatch observation.
            # A point just before the final move without one belongs to it.
            if "delivered" in points[-3]:
                continue
            ends = [j for j, p in enumerate(points[:-1]) if "delivered" in p]
            start = ends[-5] + 1 if len(ends) >= 5 else 1
            rows = []
            for p in points[start:]:
                delivered = "delivered" in p
                rows.append([ms(p["seconds"]), p["x"], ms(p["delivered"]) if delivered else None,
                             binding(p)[0] if delivered else None])
            clips.append(dict(family=family, appearance=mode, name=name, points=rows))
    return dict(schema=1, traceSHA256=sha256(traces.encode()).hexdigest(),
                selection="All strokes with multiple positions in the final move packet.",
                rows="Moves followed by lift. Null dispatch and binding mark positions coalesced into the next dispatch.",
                columns=["timestampMs", "xPt", "deliveredMs", "fraction"],
                strokes=sum(len(r["strokes"]) for r in runs), clips=clips)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iPhone", type=Path)
    parser.add_argument("iPad", type=Path)
    parser.add_argument("--packets", action="store_true",
                        help="show raw endings for strokes with a grouped final move")
    args = parser.parse_args()
    runs = [capture(root, family, platform, mode)
            for root, family, platform in ((args.iPhone, "iPhone", "iOS"), (args.iPad, "iPad", "iPadOS"))
            for mode in ("light", "dark")]
    doc = dict(schema=1, fixture="SwiftUI XCTest --study, gestures 9–12", railPt=252,
               contactColumns=["timestampMs", "deliveredMs", "xPt", "yPt", "fraction", "editing"],
               releaseColumns=["elapsedMs", "fraction", "editing"], runs=runs)
    text = render(doc)
    if args.packets:
        text = render(packets(args, runs, text))
    print(text, end="")


def render(doc):
    # Keep each event on one line for readable diffs.
    text = json.dumps(doc, ensure_ascii=False, allow_nan=False, indent=2)
    row = r"\[(?:[\s\d.,e+-]|true|false|null)+\]"
    return re.sub(row, lambda m: json.dumps(json.loads(m[0])), text) + "\n"



if __name__ == "__main__":
    main()
