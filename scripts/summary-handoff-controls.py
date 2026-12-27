#!/usr/bin/env python3
"""Check picker and switch bindings from paired portrait compare-touch --study captures."""
import argparse
import json
from pathlib import Path
import runpy

study = runpy.run_path(str(Path(__file__).with_name("summary-slider-switch.py")))["study"]
# Gesture number, file stem, requested travel, starting and follow-up binding.
CASES = [
    (4, "picker-forward", 168, 0, 2), (5, "picker-return", -168, 2, 0),
    (6, "picker-repeat-forward", 168, 0, 2), (7, "picker-repeat-return", -168, 2, 0),
    (8, "picker-hold", 0, 0, 1), (13, "switch-on", 34, False, True),
    (14, "switch-off", -34, True, False), (15, "switch-short", 10, False, True),
    (16, "switch-tap", 0, True, False),
]


def read(folder, width, case):
    number, name, dx, start, end = case
    field = "selection" if number <= 8 else "alerts"
    points = json.loads((folder / f"{number:02}-{name}.json").read_bytes())
    down, up = points[0], points[-1]
    moves = [p for p in points[1:-1] if "bindings" in p]
    if (down["phase"] != "down" or up["phase"] != "up" or bool(moves) != bool(dx)
            or any(p["phase"] != "move" for p in points[1:-1])
            or any(("bindings" in p) != ("delivered" in p) for p in points)
            or abs(up["x"] - down["x"] - dx) > 1):
        raise ValueError(f"unexpected path in {name}")
    after = up["afterRelease"]
    values = [p["bindings"][field] for p in [down, *moves, up, after]]
    if (values[:-1] != [start] * (len(values) - 1) or values[-1] != end
            or any(type(v) is not type(start) for v in values) or after["elapsed"] < .1):
        raise ValueError(f"changed binding sequence in {name}")
    x = [round(p["x"] - width / 2, 3) for p in points]
    if name == "switch-short" and max(x) >= 0:
        raise ValueError("short switch drag reached the center")
    return dict(name=name, down=values[0], up=values[-2], after=values[-1],
                xPt=[x[0], x[-1]], maxXPt=max(x), samples=len(points), moves=len(moves),
                quietMs=round(1000 * (up["seconds"] - (moves[-1] if moves else down)["seconds"]), 3),
                followUpMs=round(1000 * after["elapsed"], 3))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iPhone", type=Path)
    parser.add_argument("iPad", type=Path)
    args = parser.parse_args()
    groups = {}
    for root, platform in ((args.iPhone, "iOS"), (args.iPad, "iPadOS")):
        for mode in ("light", "dark"):
            c = study(root, platform, mode, optics=False)["conditions"]
            if not c["os"].startswith("Version 27.3 "):
                raise ValueError("expected OS 27.3")
            groups[f"{platform} {mode}"] = [read(root / mode, c["width"], case) for case in CASES]
    summary = {}
    for label, indices in (("pickerDrags", range(4)), ("pickerHold", [4]), ("switchDrags", [5, 6]),
                           ("switchShort", [7]), ("switchTap", [8])):
        records = [run[i] for run in groups.values() for i in indices]
        row = dict(contacts=len(records), deliveredMoves=sum(r["moves"] for r in records))
        for field in ("quietMs", "followUpMs", "maxXPt"):
            values = [r[field] for r in records]
            row[field] = [min(values), max(values)]
        summary[label] = row
    print(json.dumps(dict(summary=summary, runs=groups), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
