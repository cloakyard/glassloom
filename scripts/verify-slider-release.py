#!/usr/bin/env python3
"""Compare slider lift and release on the original command and presentation clocks.

Use --continuous and/or --stepped with compare-slider-motion archives, or
--paired with a compare-slider-pacing archive. The latter compares two builds
to one reference. Each result averages four matches (two orders, light/dark).

Early, half and late are first captured crossings of 25, 22.5 and 20 pt on
release, reversed on lift. The early-to-late interval cancels a constant
presentation delay. The input gap runs from the last drag to mouse up, or
from mouse up to the next press. A relift here starts after a settled release.
Use --sensitivity to also inspect the half and interval times at 10 and 20
RGB levels of contrast against the background. The primary threshold is 15.
"""
import argparse
import base64
import io
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

review = runpy.run_path(str(Path(__file__).with_name("review-slider-motion.py")))
WINDOW_MS = 180


def transition(run, phase):
    events = run["events"]
    event = events[phase]
    start = event["start"]
    times, centers, widths = np.asarray(run["frames"]).T
    times = times - start
    if times[0] >= 0 or times[-1] < WINDOW_MS or event["end"] - start < WINDOW_MS:
        raise ValueError(f"Missing frame coverage for {phase}")
    rising = phase in ("lift", "relift")
    before = widths[np.searchsorted(times, 0) - 1]
    if (rising and before > 20) or (not rising and before < 25):
        raise ValueError(f"Unexpected initial width for {phase}")
    readings = {"initial_pt": before}
    if phase != "lift":
        previous = {"drop": "return", "relift": "release",
                    "release": "back" if "back" in events else "drag-7"}[phase]
        readings["input_gap_ms"] = start - events[previous]["last"]
    active = (times >= 0) & (times <= WINDOW_MS)
    levels = (20, 22.5, 25) if rising else (25, 22.5, 20)
    for landmark, level in zip(("early_ms", "half_ms", "late_ms"), levels):
        hit = np.flatnonzero(active & (widths >= level if rising else widths <= level))
        if len(hit) == 0:
            raise ValueError(f"No observed {level} pt crossing for {phase}")
        readings[landmark] = times[hit[0]]
    readings["interval_ms"] = readings["late_ms"] - readings["early_ms"]
    if not np.any(active & (widths > 20) & (widths < 25)):
        raise ValueError(f"No intermediate frame for {phase}")
    return readings, (times, centers, widths)


def profile_mae(reference, other, window_ms=WINDOW_MS):
    """Integrate exact absolute error of the two last-presented frame sequences."""
    # A sample every 10 ms can miss a frame. Form intervals wherever either
    # recording presents a frame. No resampling, warping or inferred motion.
    ticks = np.union1d(reference[0], other[0])
    edges = np.r_[0, ticks[(ticks > 0) & (ticks < window_ms)], window_ms]
    duration = np.diff(edges)

    def seen(frames):
        times, centers, widths = frames
        i = np.searchsorted(times, edges[:-1], side="right") - 1
        return np.array([centers[i], widths[i]])

    center, width = np.abs(seen(reference) - seen(other)) @ duration / window_ms
    return {"center_mae_pt": center, "width_mae_pt": width}


def summary(groups, phase):
    rows = {label: [] for label in groups[0]}
    for group in groups:
        native, reference = transition(group["swiftui"], phase)
        rows["swiftui"].append(native)
        for label in rows:
            if label == "swiftui":
                continue
            row, frames = transition(group[label], phase)
            # Compute error within the pair, before pooling launch orders.
            delta = row["half_ms"] - native["half_ms"]
            row.update(half_signed_ms=delta, half_mae_ms=abs(delta),
                       interval_mae_ms=abs(row["interval_ms"] - native["interval_ms"]),
                       **profile_mae(reference, frames))
            rows[label].append(row)
    return {label: {key: round(float(np.mean([r[key] for r in runs])), 3)
                    for key in runs[0]} for label, runs in rows.items()}


def rim_times(runs, phases):
    """Keep threshold sensitivity separate from the standard measured profile."""
    readings = {str(level): {phase: [] for phase in phases} for level in (10, 20)}
    for run in runs:
        with Image.open(io.BytesIO(base64.b64decode(run["pixels"]))) as image:
            rows = np.asarray(image, dtype=float)
        contrast = np.abs(rows - np.median(rows[:, :16], axis=1, keepdims=True)).max(axis=2)
        for level, by_phase in readings.items():
            mask = contrast > int(level)
            left = mask.argmax(axis=1)
            right = mask[:, ::-1].argmax(axis=1)
            if not (left.all() and right.all()):
                raise ValueError("Missing or clipped rim")
            frames = np.array(run["frames"], dtype=float)
            frames[:, 2] = (mask.shape[1] - right - left) / 2
            for phase in phases:
                row, _ = transition({"frames": frames, "events": run["events"]}, phase)
                by_phase[phase].append(row)
    return {level: {phase: {key: round(float(np.mean([r[key] for r in rows])), 3)
                            for key in ("half_ms", "interval_ms")}
                    for phase, rows in table.items()} for level, table in readings.items()}


def verify(continuous=None, stepped=None, paired=None, sensitivity=False):
    versions, tables = set(), {}
    result = {"window_ms": WINDOW_MS, "groups_per_table": 4, "means": tables}
    if paired:
        builds = json.loads((paired / "builds.json").read_text())
        if not builds.get("before") or not builds.get("after") or builds["before"] == builds["after"]:
            raise ValueError("Expected distinct paired builds")
        result["paired_builds"] = builds
    for style, full in (("continuous", continuous), ("stepped", stepped)):
        phases = ["lift", "release"]
        if style == "continuous":
            phases += ["relift", "drop"]
        for name, root in (("full", full), ("paired", paired and paired / style)):
            if not root:
                continue
            modes = {"before": "smooth-double", "after": "smooth-double"} if name == "paired" else {
                "smooth": "smooth", "smooth-double": "smooth-double"}
            groups = []
            for order in ("first", "reverse"):
                for theme in ("light", "dark"):
                    folder = root / order / theme
                    group = {key: review["recording"](folder / key, theme, mode, style == "stepped")
                             for key, mode in {"swiftui": "swiftui", **modes}.items()}
                    versions.update(run["os"] for run in group.values())
                    groups.append(group)
            key = f"{name}/{style}"
            tables[key] = {phase: summary(groups, phase) for phase in phases}
            if sensitivity:
                result.setdefault("rim_sensitivity", {})[key] = {
                    label: rim_times([g[label] for g in groups], phases) for label in groups[0]}
    if len(versions) != 1:
        raise ValueError("Expected a common OS for the recordings")
    result["os"] = versions.pop()
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("paired", "continuous", "stepped", "check-recorded"):
        parser.add_argument("--" + option, type=Path)
    parser.add_argument("--sensitivity", action="store_true")
    args = parser.parse_args()
    if not (args.continuous or args.stepped or args.paired):
        parser.error("Supply --continuous, --stepped or --paired")
    report = verify(args.continuous, args.stepped, args.paired, args.sensitivity)
    if args.check_recorded and report != json.loads(args.check_recorded.read_text()):
        parser.error("Recorded release measurements changed")
    print(json.dumps(report, indent=2, allow_nan=False))
