"""Compare eight WebGPU taps with the shipping filter and the SwiftUI charts."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np

HERE = Path(__file__).resolve().parent
previous = runpy.run_path(str(HERE.with_name("material-stratified") / "verify.py"))
bounded = previous["bounded"]
VARIANTS = ("base", "eight")
HELD_OUT = (14, 18)
WIDTHS = previous["WIDTHS"] + (6, 9, 15, 3, 10, 12, 19) + HELD_OUT


def changes(folder, name, scale, width):
    """Keep motion visible per thickness even when the average improves."""
    prefix = f"{name}-{scale}"
    stem = prefix if width == 8 else f"{prefix}-w{width}"
    samples = 2 * width + 1
    frames = bounded["split"]["atlas"](folder, None, stem, None, scale, range(samples), True)
    rows = [bounded["probe"]["stripe_pixels"](frame, scale) for frame in frames]
    differences = np.abs(np.diff(np.asarray(rows, dtype=float), axis=0))
    return differences.mean(axis=(0, 2, 3, 4))


def assess(folder, results, *, decimals=5):
    for name, values in results.items():
        by_plate = {}
        for scale, motion in values["phaseDelta"].items():
            by_plate[scale] = {}
            for width, delta in motion.items():
                differences = changes(folder, name, int(scale), int(width))
                assert abs(differences.mean() - delta) <= .0000051
                by_plate[scale][width] = differences.round(decimals).tolist()
        values["byThickness"] = by_plate


def check(results):
    base, filtered = (results[v] for v in VARIANTS)
    for layout in ("normal", "shift"):
        for key, value in filtered[layout].items():
            assert value < base[layout][key], (layout, key)
    assert not filtered["higherErrors"]
    assert min(filtered["minInkRatio"][1]) >= 4.5
    assert np.all(np.asarray(filtered["minInkRatio"]) >= base["minInkRatio"])
    changes = []
    for scale, motion in filtered["phaseDelta"].items():
        for width, delta in motion.items():
            assert delta < base["phaseDelta"][scale][width], (scale, width)
            row = np.asarray(filtered["byThickness"][scale][width]) - base["byThickness"][scale][width]
            changes.extend(row)
    values = np.asarray(changes)
    assert len(values) == 160
    print(f"Plate changes across sweeps: {sum(values < 0)} lower, {sum(values == 0)} equal, {sum(values > 0)} higher")
    return values


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--folder", type=Path, default=HERE)
    parser.add_argument("--timing", nargs="+", type=Path)
    args = parser.parse_args()
    if not __debug__ or (args.pack and args.folder.resolve() == HERE):
        parser.error("Use assertions and choose a separate --folder for fresh captures.")
    results = bounded["verify"](args.folder, args.pack, variants=VARIANTS, widths=WIDTHS)
    assess(args.folder, results)
    metadata = json.loads((args.folder / "capture.json").read_text())
    finishes = {}
    for row in metadata["observations"]:
        assert finishes.setdefault(row["name"], row["finish"]) == row["finish"]
    assert len(set(finishes.values())) == len(VARIANTS)
    path = args.folder / "results.json"
    if args.pack:
        path.write_text(json.dumps(results, indent=2) + "\n")
    assert results == json.loads(path.read_text())
    values = check(results)
    if args.folder == HERE:
        # The archive includes individual regressions behind the improved means.
        assert (values > 0).sum() == 38 and (values == 0).sum() == 6
    timing = args.timing or [args.folder / f"timing-{n}.json" for n in "abc"]
    previous["timings"](timing, metadata, "eight")
    print("16 ordinary and 16 protected charts, 1,432 phase images at 16 widths.")


if __name__ == "__main__":
    main()
