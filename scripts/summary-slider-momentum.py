#!/usr/bin/env python3
"""Export delivered SwiftUI slider events and binding probes from compare-touch --study."""
import argparse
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iPhone", type=Path)
    parser.add_argument("iPad", type=Path)
    args = parser.parse_args()
    runs = [capture(root, family, platform, mode)
            for root, family, platform in ((args.iPhone, "iPhone", "iOS"), (args.iPad, "iPad", "iPadOS"))
            for mode in ("light", "dark")]
    doc = dict(schema=1, fixture="SwiftUI XCTest --study, gestures 9–12", railPt=252,
               contactColumns=["timestampMs", "deliveredMs", "xPt", "yPt", "fraction", "editing"],
               releaseColumns=["elapsedMs", "fraction", "editing"], runs=runs)
    # Keep each event on one line for readable diffs.
    text = json.dumps(doc, ensure_ascii=False, allow_nan=False, indent=2)
    print(re.sub(r'\[[\s\d.,e+-]+(?:false|true)?\s*\]', lambda m: json.dumps(json.loads(m[0])), text))


if __name__ == "__main__":
    main()
