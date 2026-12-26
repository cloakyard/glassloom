"""Separate slider reversal displacement from first visible movement.

Read compare-slider-pacing (--paired) or compare-slider-motion --travel
(--continuous) rows. Run the archive's own verifier first. Input commands
and recorded pixels alone cannot separate encoder, display and capture delay.
All times are relative to the local command, without phase corrections.
"""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np

travel = runpy.run_path(str(Path(__file__).with_name("verify-slider-travel.py")))
tracking = travel["tracking"]


def landmarks(run):
    times, x = run.times, run.center
    turn = run.events["back"][0]
    apex = np.flatnonzero((times >= turn - 40) & (times <= turn + 70))
    if not len(apex):
        raise ValueError("No turn frame")
    peak = apex[np.argmax(x[apex])]
    # Include intervals straddling either edge of the inspection window.
    gaps = np.diff(times)[(times[1:] > turn - 40) & (times[:-1] < turn + 70)]

    def first_after(at, visible):
        samples = np.flatnonzero((times >= at) & (times <= at + 100) & visible)
        if not len(samples):
            raise ValueError("No visible response within 100 ms")
        return times[samples[0]]

    # The first movement after each hold is free of any uncertainty about
    # the previous target. Use >1 pt to exclude changes in the visible rim.
    departures = []
    for leg in ("fast", "out"):
        origin, step = tracking["LEGS"][leg]
        start = run.events[leg][0]
        departures.append(first_after(start, (x - origin) * np.sign(step) > 1) - start)
    inward = first_after(max(turn, times[peak]), x < x[peak] - 1)
    crossings = [v for v in tracking["crossings"](run, "back") if v is not None]
    if len(crossings) < len(run.events["back"]) - 1:
        raise ValueError("Missing reverse half-steps")
    return dict(from_rest_ms=np.mean(departures), apex_ms=times[peak] - turn,
                apex_pt=x[peak], inward_ms=inward - turn, gap_ms=max(gaps),
                reverse_half_step_ms=np.mean(crossings), observed=len(crossings))


def interval_error(ref, run):
    # Compare all visible frames across matching command intervals. Frame
    # boundaries split the interval exactly. No interpolation of the artwork.
    def frames(trace, start, end):
        t = trace.times
        phase = (t[(t > start) & (t < end)] - start) / (end - start)
        return np.r_[0., phase], trace.center[trace.index(start):np.searchsorted(t, end)]

    values = []
    for i in range(len(ref.events["back"]) - 1):
        a, b = [frames(r, *r.events["back"][i:i + 2]) for r in (ref, run)]
        phases = np.unique(np.r_[a[0], b[0], 1.])
        x, y = [v[np.searchsorted(t, phases[:-1], side="right") - 1] for t, v in (a, b)]
        values.append(np.average(np.abs(x - y), weights=np.diff(phases)))
    return np.mean(values)


def inspect(root, paired):
    runs, versions = {}, set()
    groups = ("swiftui", "before", "after") if paired else ("swiftui", "smooth", "smooth-double")
    for order in ("first", "reverse"):
        for theme in ("light", "dark"):
            path = (root / "continuous" if paired else root) / order / theme
            row = {}
            for label in groups:
                mode = "smooth-double" if label in ("before", "after") else label
                run, _ = tracking["checked"](path / label, theme, mode)
                versions.add(run.os)
                if label == "swiftui":
                    ref = run
                frames = travel["intermediate"](run, mode)["frames_in_motion"]
                row[label] = dict(**landmarks(run), travel_pt=tracking["travel_errors"](ref, run)["back"],
                                  interval_pt=interval_error(ref, run),
                                  intermediate=sum(v["intermediate"] for v in frames.values()),
                                  frames=sum(v["total"] for v in frames.values()))
            runs[f"{order}/{theme}"] = row
    if len(versions) != 1:
        raise ValueError("Different macOS versions")
    summary = {}
    for label in groups:
        items = [v[label] for v in runs.values()]
        summary[label] = {k: int(sum(v[k] for v in items)) if k in ("observed", "frames", "intermediate")
                          else round(float(np.mean([v[k] for v in items])), 3) for k in items[0]}
    for group in runs.values():
        for values in group.values():
            for k, v in values.items():
                if isinstance(v, np.floating):
                    values[k] = round(float(v), 3)
    return dict(summary=summary, runs=runs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--paired", type=Path)
    group.add_argument("--continuous", type=Path)
    args = parser.parse_args()
    print(json.dumps(inspect(args.paired or args.continuous, args.paired is not None), indent=2))
