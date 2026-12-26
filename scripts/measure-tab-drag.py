#!/usr/bin/env python3
"""Compare the moving tab rim against two replay-tab-input.mjs --drag traces.

One optical sample per identifiable delivered position on the ten full
sweeps. The fixture marker and bar share a movie frame, but the simulator
and browser have separate presentation clocks.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import runpy

import numpy as np

HERE = Path(__file__).resolve().parent
reader = runpy.run_path(str(HERE/"measure-tab-press.py"))
frames = runpy.run_path(str(HERE/"compare-tabs"))["frames"]
SWEEPS = tuple(f"{speed}-{side}" for speed in ("sweep", "flick", "medium", "repeat", "fast")
               for side in ("forward", "back"))


def marker(rows, scale, left):
    """Return the zero-based sweep index and window coordinate for a green movement stamp."""
    r, g, b = rows[1, 20*scale]
    if not (r < 100 and g > 140 and b < 100):
        return None
    r, g, b = rows[0, 35*scale::6*scale].T
    ids = np.flatnonzero((r < 100) & (g > 150) & (b > 150))
    if len(ids) != 1 or not 15 <= ids[0] < 15+len(SWEEPS):
        return None
    # The six-point magenta probe sits above the phase color. Unlike
    # the cyan identifier, its row has the same origin as the bar crop.
    r, g, b = rows[2].T
    pixels = np.flatnonzero((r > 150) & (g < 105) & (b > 145))
    if abs(len(pixels)-scale*6) > 2 or np.ptp(pixels) > scale*6+2:
        return None
    return int(ids[0]), left+float(pixels.mean()+.5)/scale


def validate(before, after):
    if any(before[k] != after[k] for k in ("conditions", "targets")):
        raise ValueError("Expected identical conditions and targets")
    for index, name in enumerate(SWEEPS, 15):
        a, b = (study["gestures"][index] for study in (before, after))
        if a["name"] != name or b["name"] != name:
            raise ValueError(f"Expected {name}")
        paths = [[(p["x"], p["delivered"]) for p in g.get("drag", [])] for g in (a, b)]
        if not paths[0] or paths[0] != paths[1]:
            raise ValueError(f"Mismatched or missing {name} --drag packets")


def match(points, x, scale):
    # Repeated coordinates do not identify an instant in a hold.
    matches = [j for j, p in enumerate(points) if abs(p["x"]-x)*scale <= 1+1e-6]
    return matches[0] if len(matches) == 1 else None


def measure(recording, before, after, counts):
    validate(before, after)
    theme = before["conditions"]["backdrop"]
    if before["conditions"] != json.loads((recording/theme/"conditions.json").read_text()):
        raise ValueError("Movie and contact conditions differ")
    for i, name in enumerate(SWEEPS, 15):
        contacts = json.loads((recording/theme/f"gesture-{i+1}.json").read_text())
        path = [(p["x"], p["delivered"]) for p in contacts if p["phase"] == "move" and "delivered" in p]
        if path != [(p["x"], p["delivered"]) for p in before["gestures"][i]["drag"]]:
            raise ValueError(f"Replay and recording have different {name} packets")
    targets = [t["rect"] for t in before["targets"]]
    scale = before["conditions"]["scale"]
    hits = set()
    for markers, bar in frames(recording/f"{theme}.mp4", before):
        stamp = marker(markers, scale, before["crop"][0])
        if stamp is None:
            continue
        i, x = stamp
        a, b = (study["gestures"][i] for study in (before, after))
        j = match(a["drag"], x, scale)
        if j is None:
            counts["unmatched frames"] += 1
            continue
        if (i, j) in hits:
            counts["repeated frames"] += 1
            continue
        hits.add((i, j))
        native = reader["rim"](bar, scale, targets)
        lenses = [g["drag"][j]["lens"] for g in (a, b)]
        if native is None or None in lenses:
            counts["unreadable pairs"] += 1
            continue
        name = a["name"]
        sign = reader["direction"]("press-last" if name.endswith("forward") else "press-first", targets)
        row = dict(theme=theme, sweep=name, packet=j, direction=sign, native=native)
        for key, (left, _, width, _) in zip(("before", "after"), lenses):
            row[key] = (left+width/2, width)
        yield row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("recording", "before", "after"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--json", type=Path)
    parser.add_argument("--held-out", action="store_true", help="independent recording unused for tuning")
    args = parser.parse_args()
    a, b = reader["load"](args.before), reader["load"](args.after)
    counts = Counter()
    rows = [r for theme in a for r in measure(args.recording, a[theme], b[theme], counts)]
    builds = {"before": a["dark"]["build"], "after": b["dark"]["build"]}
    totals = {}
    for key in ("all", "light", "dark", *SWEEPS):
        names = (key,) if key in SWEEPS else SWEEPS
        themes = (key,) if key in a else tuple(a)
        data = reader["summary"]([r for r in rows if r["sweep"] in names and r["theme"] in themes], builds)
        data["total"] = sum(len(g["drag"]) for t in themes for g in a[t]["gestures"] if g["name"] in names)
        totals[key] = data
        print(key, data)
    if not all(d["used"] for d in totals.values()):
        parser.error("Missing a whole sweep")
    if args.json:
        report = dict(role="held-out" if args.held_out else "calibration", conditions=a["dark"]["conditions"],
                      builds=builds, excluded=counts, summary=totals)
        args.json.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")


if __name__ == "__main__":
    main()
