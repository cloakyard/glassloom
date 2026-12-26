#!/usr/bin/env python3
"""Compare the four SwiftUI tab switch presses in a compare-tabs review with Web bounds.

One observation per readable fixture stamp, including repeated presentations.
This estimates the horizontal optical rim in points, not presentation latency,
the vertical profile, release motion or the underlying SwiftUI layer bounds.
"""
import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np
from PIL import Image


TRIPS = {"press-next": (0, 1), "press-back": (1, 0), "press-last": (0, 2), "press-first": (2, 0)}
SWITCHES = tuple(TRIPS)


def direction(name, targets):
    """Sign of travel in window coordinates, including mirrored targets."""
    a, b = TRIPS[name]
    centers = [x+width/2 for x, _, width, _ in targets]
    if centers[a] == centers[b]:
        raise ValueError("Coincident tab centers")
    return 1 if centers[b] > centers[a] else -1


def rim(rgb, scale, targets):
    """Locate both curved edges using only native pixels and accessibility frames."""
    x0, y0, _, height = targets[0]
    right = targets[-1][0] + targets[-1][2]
    # compare-tabs centres the 96 pt strip on the bar, with 32 pt side margins.
    h, w = rgb.shape[:2]
    if (h, w) != (96*scale, 2*round((right-x0+64)*scale/2)) or y0+height/2 < 48:
        raise ValueError("Expected a full, centred compare-tabs crop")
    origin = round((x0+right)*scale/2) - w//2
    span = round(height*scale*.4)
    y = np.arange(-span, span)
    strip = rgb[h//2+y].astype(np.float32)
    # Contrast against both neighbours picks up bright and dark rims. Clip
    # individual contributions so a few rows of text cannot dominate a side.
    d = np.abs(strip[:, 2:-2]-strip[:, :-4]) + np.abs(strip[:, 2:-2]-strip[:, 4:])
    field = np.pad(np.minimum(d.mean(axis=2)/42, 1), ((0, 0), (2, 2)))

    def arcs(pixels):
        scores = np.zeros(w)
        for radius in np.arange(.45*height, .89*height, 2)*scale:
            dx = np.rint(radius - np.sqrt(radius**2 - (y+.5)**2)).astype(int)
            end = w - dx.max()
            arc = pixels[np.arange(len(y))[:, None], dx[:, None]+np.arange(end)]
            scores[:end] = np.maximum(scores[:end], arc.mean(axis=0))
        return scores

    # The plate has mirrored shoulders. Remove the strongest common arc.
    # A lifted rim beyond the shoulder can also show an inner reflection.
    left, right = arcs(field), arcs(field[:, ::-1])
    shoulder = np.arange(17*scale, 31*scale)
    common = np.minimum(left, right)
    peak = shoulder[common[shoulder].argmax()]
    for side in (left, right):
        if common[peak] > .5:
            side[peak-2*scale:peak+2*scale+1] = 0
        if side[:17*scale].max() >= .7:
            side[shoulder] = 0

    # Require support on each side and a plausible loaded slot width. Omit
    # ambiguous peaks instead of choosing whichever is nearest the Web lens.
    a, b = np.flatnonzero(left > .48), np.flatnonzero(right > .48)
    widths = (w-1-a[:, None]-b)/scale
    slots = [t[2] for t in targets]
    valid = (widths >= .95*min(slots)) & (widths <= 1.5*max(slots))
    if not valid.any():
        return None
    scores = left[a, None]*right[b]*valid
    i, j = np.where(scores >= .95*scores.max())
    if max(np.ptp(a[i]), np.ptp(b[j])) > 4*scale:
        return None
    # Average ties. Choosing the outer point of each saturated peak would
    # overestimate the width by up to three pixels even on a clean capsule.
    i, j = np.where(scores == scores.max())
    p, q = a[i].mean(), b[j].mean()
    return (float((origin+(w+p-q)/2)/scale), float((w-1-p-q)/scale))


def load(path):
    studies = json.loads(path.read_text())
    themes = {study["conditions"]["backdrop"]: study for study in studies}
    if len(studies) != 2 or set(themes) != {"dark", "light"}:
        raise ValueError("Expected one light and one dark replay")
    a, b = studies
    if a["build"] != b["build"] or any(a["conditions"][k] != b["conditions"][k]
                                        for k in ("platform", "device", "scale", "os")):
        raise ValueError("Measure each device, OS and Web build separately")
    return themes


def switches(studies):
    first = studies[0]
    if any(s[k] != first[k] for s in studies for k in ("conditions", "targets")):
        raise ValueError("Compare replays of the same fixture and targets")
    if not first["conditions"].get("tabPressProbe"):
        raise ValueError("Expected tab press markers")
    for index, name in enumerate(SWITCHES, 26):
        gestures = [s["gestures"][index-1] for s in studies]
        if any(g["name"] != name for g in gestures):
            raise ValueError(f"Expected {name} at gesture {index}")
        clocks = [[p["elapsed"] for p in g["press"]] for g in gestures]
        if not clocks[0] or any(clock != clocks[0] for clock in clocks):
            raise ValueError(f"Mismatched or missing {name} press clocks")
        for j, elapsed in enumerate(clocks[0]):
            yield index, name, j, elapsed, [g["press"][j]["lens"] for g in gestures]


def measure(review, replays):
    for theme, study in replays["before"].items():
        conditions = study["conditions"]
        targets = [t["rect"] for t in study["targets"]]
        for i, name, j, elapsed, lenses in switches([r[theme] for r in replays.values()]):
            path = review / f"{theme}-{i}-press-{j}.png"
            row = dict(frame=path.name, switch=name, theme=theme, ms=elapsed*1000,
                       direction=direction(name, targets))
            if not path.is_file():
                row["omit"] = "unreadable stamp"
            else:
                with Image.open(path) as image:
                    native = rim(np.asarray(image.convert("RGB")), conditions["scale"], targets)
                if not native:
                    row["omit"] = "weak or ambiguous rim"
                elif any(lens is None for lens in lenses):
                    row["omit"] = "missing Web lens"
                else:
                    row["native"] = native
                    for key, (x, _, width, _) in zip(replays, lenses):
                        row[key] = (x+width/2, width)
            yield row


def summary(rows, replays):
    used = [r for r in rows if "native" in r]
    result = dict(used=len(used), total=len(rows))
    if used:
        for key in replays:
            errors = [np.subtract(r[key], r["native"]) for r in used]
            center, width = np.mean(np.abs(errors), axis=0)
            # Project onto travel so opposite switches don't cancel a
            # systematic lead or lag. Keep absolute errors alongside it.
            bias = np.mean([error[0]*r["direction"] for error, r in zip(errors, used)])
            result[key] = dict(centerMAE=round(float(center), 3), widthMAE=round(float(width), 3),
                               centerBias=round(float(bias), 3))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("review", type=Path, help="tab-review-* directory with bounds.json and PNGs")
    parser.add_argument("--compare", type=Path, help="second bounds.json from replay-tab-input.mjs")
    parser.add_argument("--held-out", action="store_true", help="label an independent capture unused for tuning")
    parser.add_argument("--json", type=Path, help="write per-stamp (center, width) pairs and summaries")
    args = parser.parse_args()
    replays = {"before": load(args.review/"bounds.json")}
    if args.compare:
        replays["after"] = load(args.compare)
    rows = list(measure(args.review, replays))
    groups = {"all": rows}
    for key, labels in (("theme", ("light", "dark")), ("switch", SWITCHES)):
        for label in labels:
            groups[label] = [r for r in rows if r[key] == label]
    for lo, hi in ((0, 100), (100, 225), (225, 350)):
        groups[f"{lo}–{hi} ms"] = [r for r in rows if lo <= r["ms"] < hi]
    groups["350+ ms"] = [r for r in rows if r["ms"] >= 350]
    for label, names in (("short", SWITCHES[:2]), ("long", SWITCHES[2:])):
        groups[f"{label} 0–100 ms"] = [r for r in groups["0–100 ms"] if r["switch"] in names]
    for name in SWITCHES[2:]:
        groups[f"{name} 0–100 ms"] = [r for r in groups["0–100 ms"] if r["switch"] == name]
    conditions = replays["before"]["dark"]["conditions"]
    builds = {key: replay["dark"]["build"] for key, replay in replays.items()}
    role = "held-out" if args.held_out else "calibration"
    skipped = Counter(r["omit"] for r in rows if "omit" in r)
    totals = {name: summary(group, replays) for name, group in groups.items()}
    print(role, conditions["platform"], conditions["os"], conditions["device"], "Simulator touch")
    print("Web errors in points (center MAE / width MAE / center bias, + ahead)", " then ".join(replays))
    for name, group in totals.items():
        values = [f"{group[k]['centerMAE']:6.2f} / {group[k]['widthMAE']:6.2f} / {group[k]['centerBias']:+6.2f}"
                  for k in replays if k in group]
        print(f"{name:21} {group['used']:3}/{group['total']:<3}", *values)
    print("Omitted", dict(skipped))
    if args.json:
        report = dict(role=role, conditions=conditions, builds=builds, omitted=skipped, summary=totals,
                      coordinates=["centerPt", "widthPt"], observations=rows)
        args.json.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")
    if not totals["all"]["used"]:
        parser.error("No reliable paired rim measurements")


if __name__ == "__main__":
    main()
