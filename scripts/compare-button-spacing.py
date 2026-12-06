#!/usr/bin/env python3
"""Compare close wheel pairs by delivered interval across the two archived runs."""
import argparse
import json
from pathlib import Path

import numpy as np

from button_scroll_metrics import positions_for, reference
from toolbar_metrics import indexed_recordings


def classify(events, positions):
    """The originating display tick identifies close pairs, regardless of timer delay."""
    bins = {k: dict(pairs=0, first=0, second=0) for k in ("under_2_ms", "2_to_under_4_ms", "at_least_4_ms")}
    for step in range(1, 289, 2):
        a, b = events[step-1:step+1]
        if a["callback_ms"] != b["callback_ms"]:
            continue
        gap = b["ms"] - a["ms"]
        assert gap > 0
        row = bins["under_2_ms" if gap < 2 else "2_to_under_4_ms" if gap < 4 else "at_least_4_ms"]
        row["pairs"] += 1
        row["first"] += step in positions
        row["second"] += step+1 in positions
    return bins


def compare(root, paired):
    report = json.loads((root/"results.json").read_text())
    assert report["reversed"] == paired and report["processes"] == 16
    chart = reference("stripes")
    apps = ["swiftui", "timeout", "adaptive", "gpui"] if paired else ["swiftui", "gpui", "adaptive", "timeout"]
    rates = (120, 60) if paired else (60, 120)
    streams = ("window", "display") if paired else ("window",)
    totals, differences = {}, {}
    for theme in ("light", "dark"):
        folders = [root/theme/app/str(rate) for rate in rates for app in apps]
        if paired:
            folders += [p/"display" for p in folders]
        atlas, indices = indexed_recordings(folders, root/theme/"frames.webp", (224, 80))
        positions, _ = positions_for(atlas, chart, root)
        baseline = {name: {} for name in streams}
        for rate in rates:
            for app in apps:
                key = f"{theme}/{app}/{rate}"
                trial = report["runs"][key]["spacing"]["short"]["outward"]
                events = json.loads((root/key/"timeline.json").read_text())["events"]
                for name in streams:
                    path = root/key if name == "window" else root/key/"display"
                    tiles = indices[path]
                    bins = classify(events, set(positions[tiles]))
                    assert sum(b["pairs"] for b in bins.values()) == trial["pairs"] == 72
                    for step in ("first", "second"):
                        assert sum(b[step] for b in bins.values()) == trial[name][step]
                    counts = totals.setdefault(app, {}).setdefault(name, {})
                    for label, bucket in bins.items():
                        group = counts.setdefault(label, dict.fromkeys(bucket, 0))
                        for field, value in bucket.items():
                            group[field] += value
                    if app == "swiftui":
                        continue
                    # Compare each distinct crop to the first GPUI crop at
                    # this position in the same appearance and stream.
                    for tile in dict.fromkeys(tiles):
                        offset = int(positions[tile])
                        first = baseline[name].setdefault(offset, tile)
                        if tile != first:
                            delta = np.abs(atlas[tile].astype(np.int16)-atlas[first])
                            differences.setdefault(key, {}).setdefault(name, []).append(
                                dict(offset=offset, max_channel=int(delta.max()), mae=round(float(delta.mean()), 6)))
    return dict(close_pairs=totals, pixel_differences=differences)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    result = dict(original=compare(args.root, False), reverse=compare(args.root/"display", True))
    output = args.root/"intervals.json"
    if args.check_recorded:
        assert json.loads(output.read_text()) == result, output
        print("Reproduced delivered intervals and per-position differences", output)
    else:
        output.write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")
        print("Saved", output)
