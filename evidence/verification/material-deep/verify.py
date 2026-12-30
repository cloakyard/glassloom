"""Compare deeper WebGPU prefiltering with the shipping filter and the SwiftUI charts."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np

HERE = Path(__file__).resolve().parent
eight = runpy.run_path(str(HERE.with_name("material-eight") / "verify.py"))
bounded = eight["bounded"]
VARIANTS = ("base", "deep")
HELD_OUT = (22, 24, 25, 26)
WIDTHS = eight["WIDTHS"] + (16, 20, 21, 23) + HELD_OUT


def check_bounds(runs):
    """Check all five read rectangles using the 160 × 80 pt test panel."""
    for run in runs:
        s = run["scale"]
        assert run["bounds"] == run["footprints"][2]
        for radius, bounds in zip((6.5, 7, 8, 11, 13.5), run["footprints"], strict=True):
            depth = int(np.ceil(np.log2(radius * s)))
            if run["name"] == "deep":
                depth += int(radius > 6.5)
            else:
                depth = min(depth, 4)
            pad = int(np.ceil(1 + .75 * radius * s)) + 3 * (1 << depth)
            assert bounds == dict(x=432*s - pad, y=260*s - pad,
                                  width=160*s + 2*pad, height=80*s + 2*pad), run


def check(results):
    base, filtered = (results[v] for v in VARIANTS)
    for layout in ("normal", "shift"):
        for key, value in filtered[layout].items():
            assert value < base[layout][key], (layout, key)
    assert not filtered["higherErrors"]
    assert min(filtered["minInkRatio"][1]) >= 4.5
    assert np.all(np.asarray(filtered["minInkRatio"]) >= base["minInkRatio"])
    changes, held = [], []
    for scale, motion in filtered["phaseDelta"].items():
        for width, delta in motion.items():
            assert delta < base["phaseDelta"][scale][width], (scale, width)
            row = np.asarray(filtered["byThickness"][scale][width]) - base["byThickness"][scale][width]
            changes.extend(row)
            if int(width) in HELD_OUT:
                held.extend(row)
    values = np.asarray(changes)
    assert len(values) == (len(WIDTHS) + 1) * 2 * 5
    assert (values.reshape(-1, 5).mean(axis=0) < 0).all()
    assert len(held) == len(HELD_OUT) * 10
    assert max(held) < 0
    print(f"Plate changes across sweeps: {sum(values < 0)} lower, {sum(values == 0)} equal, {sum(values > 0)} higher")
    return values


def check_prior(results):
    """Confirm the previous 38 failures against an independently captured baseline."""
    old = json.loads((eight["HERE"] / "results.json").read_text())
    recovered = []
    for scale, widths in old["base"]["byThickness"].items():
        for width, row in widths.items():
            mask = np.asarray(old["eight"]["byThickness"][scale][width]) > row
            before, after = (np.asarray(results[name]["byThickness"][scale][width]) for name in VARIANTS)
            assert np.abs(before - row).max() <= .0000051
            recovered.extend((before - after)[mask])
    assert len(recovered) == 38
    assert min(recovered) == 0 and sum(d > 0 for d in recovered) == 37


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--folder", type=Path, default=HERE)
    parser.add_argument("--timing", nargs="+", type=Path)
    args = parser.parse_args()
    if not __debug__ or (args.pack and args.folder.resolve() == HERE):
        parser.error("Use assertions and choose a separate --folder for fresh captures.")
    results = bounded["verify"](args.folder, args.pack, variants=VARIANTS, widths=WIDTHS, check_bounds=check_bounds)
    # One code in one channel at the largest patch and longest sweep
    # moves its mean by 1/(52 * 128 * 32 * 3), more than 0.0000015.
    eight["assess"](args.folder, results, decimals=8)
    metadata = json.loads((args.folder / "capture.json").read_text())
    finishes, planners = {}, {}
    for row in metadata["observations"]:
        assert finishes.setdefault(row["name"], row["finish"]) == row["finish"]
        assert planners.setdefault(row["name"], row["planner"]) == row["planner"]
    assert len(set(planners.values())) == len(VARIANTS)
    assert len(set(finishes.values())) == len(VARIANTS)
    path = args.folder / "results.json"
    if args.pack:
        path.write_text(json.dumps(results, indent=2) + "\n")
    assert results == json.loads(path.read_text())
    values = check(results)
    if args.folder == HERE:
        check_prior(results)
        assert sum(values == 0) == 7
    timing = args.timing or [args.folder / f"timing-{n}.json" for n in "abc"]
    means = {1: [], 2: []}
    for path in timing:
        runs = json.loads(path.read_text())["runs"]
        for scale in (1, 2):
            base, deep = (np.mean([run["ns"] for run in runs if run["name"] == name and run["scale"] == scale])
                          for name in VARIANTS)
            means[scale].append(deep - base)
        for run in runs:
            assert run["planner"] == planners[run["name"]]
    eight["previous"]["timings"](timing, metadata, "deep")
    frames = 4 * sum(2 * width + 1 for width in WIDTHS + (8,))
    print(f"16 ordinary and 16 protected charts, {frames:,} phase images at {len(WIDTHS)+1} widths.")
    assert (values <= 0).all()
    if args.folder == HERE and not args.timing:
        # Preserve the recorded performance trade-off in the archive.
        assert max(means[1]) < 0
        assert sum(d > 0 for d in means[2]) == 2 and np.mean(means[2]) > 0


if __name__ == "__main__":
    main()
