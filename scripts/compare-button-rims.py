"""Score two button replays on the same SwiftUI frames, independent of presentation time."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np

from button_optics import LAST, RIM, RUNS, SCROLL, X, grid_frames, recording
from button_scroll_metrics import mae, positions_for, reference
from toolbar_metrics import indexed_recordings


def recorded_sweeps(theme, expected):
    # Restrict the newer comparison to the same offsets as the live
    # window study. Never fill missing frames by interpolation.
    study = runpy.run_path(str(Path(__file__).with_name("verify-button-motion.py")))
    root = study["STUDY"] / theme
    paths = [root / app / str(rate) for rate in study["RATES"] for app in study["APPS"]]
    frames, indices = indexed_recordings(paths, root / "frames.webp", (224, 80))
    offsets, _ = positions_for(frames, expected, root)
    for rate in study["RATES"]:
        images = {}
        for app in study["APPS"]:
            path = root / app / str(rate)
            data = json.loads((path / "timeline.json").read_text())
            ids = indices[path]
            first = study["arrivals"](offsets[ids], data["frames_ms"], data["events"][384]["ms"])
            images[app] = {step: ids[i] for step, i in first.items()}
        steps = np.array(sorted(images["swiftui"].keys() & images["layer"].keys()))
        yield f"27.3.1/{rate}", steps, frames[[images["swiftui"][step] for step in steps]]


def samples(theme, scene, expected):
    stripes = scene == "stripes"
    path = SCROLL / ("paired/stripes" if stripes else "exposure/photos") / theme
    for run in RUNS[scene]:
        yield f"27.2.1/{run}", *recording(path / "swiftui" / run, expected, stripes)
    if stripes:
        yield from recorded_sweeps(theme, expected)


def measure(frames, native, steps, adjacent):
    error = frames[steps][:, RIM].astype(np.int16) - native[:, RIM]
    flat = abs(X[RIM]) < 64
    return dict(rim=mae(error), change=mae(np.diff(error, axis=0)[adjacent]),
                straight=mae(error[:, flat]), ends=mae(error[:, ~flat]))


def compare(before, after):
    result = {}
    for theme in ("light", "dark"):
        for scene in LAST:
            expected = reference(scene)
            grids = [grid_frames(root, theme, scene) for root in (before, after)]
            for grid, root in zip(grids, (before, after)):
                offsets, _ = positions_for(grid, expected, root)
                np.testing.assert_array_equal(offsets, np.arange(LAST[scene] + 1))
            for name, steps, native in samples(theme, scene, expected):
                key = f"{theme}/{scene}/{name}"
                adjacent = abs(np.diff(steps)) == 1
                assert adjacent.sum() >= (100 if scene == "stripes" else 70), key
                old, new = (measure(grid, native, steps, adjacent) for grid in grids)
                result[key] = dict(positions=len(steps), adjacent=int(adjacent.sum()), before=old, after=new)
                print(key, old["rim"], new["rim"], old["change"], new["change"])
                assert new["rim"] < old["rim"] and new["ends"] < old["ends"], key
                assert new["change"] <= old["change"] + 0.02, key
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = compare(args.before, args.after)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
