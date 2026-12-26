"""Compare stepped SwiftUI and GlassSlider travel using compositor-timestamped pixels."""
import argparse
import json
from pathlib import Path
import runpy
import shutil

import numpy as np
from PIL import Image

tracking = runpy.run_path(str(Path(__file__).with_name("verify-slider-tracking.py")))
MODES = ("swiftui", "layer", "smooth", "smooth-double")


def recording(folder, theme, mode, *, legacy=False):
    info = json.loads((folder/"timeline.json").read_text())
    assert info["key"] and info["scale"] == 2 and info["windowHeightPx"] in (680, 682)
    assert info["schedule"] == mode and info["dark"] == (theme == "dark") and info["final"] == 6000
    assert not any(info[k] for k in ("reduceMotion", "increaseContrast", "reduceTransparency"))
    expected = (list(range(5500, 1999, -500)) + list(range(2500, 6001, 500))) * 4
    edits = info["edits"]
    # SwiftUI can write a floating-point equivalent of the initial 60% on press.
    assert edits == expected or (mode == "swiftui" and edits == [6000, *expected]), (folder, "off-grid or missing edit", edits)
    if mode != "swiftui":
        assert info["changes"] == len(expected) and info["declined"] == 0
    times = np.array(info["frames_ms"])
    assert len(times) > 1 and np.all(np.diff(times) > 0)
    raw, path = folder/"frames.bgra", folder/"sections.png"
    if raw.exists():
        frames = np.memmap(raw, mode="r", dtype=np.uint8).reshape(len(times), 80, 400, 4)
        rows = frames[:, 32, :, 2::-1]
        Image.fromarray(rows).save(path)
    with Image.open(path) as image:
        assert image.size == (400, len(times))
        pixels = np.asarray(image.convert("RGB"))
        if raw.exists():
            assert np.array_equal(pixels, rows)
    width, offset = np.array([tracking["motion"]["thumb_row"](row) for row in pixels]).T
    final = tracking["snapshot"](folder, info)
    assert final == (width[-1], offset[-1]) and abs(final[0]-19) <= 1 and abs(final[1]-25) <= .5
    center = offset + 180

    def sample(t):
        index = np.searchsorted(times, t, side="right") - 1
        assert np.all(index >= 0)
        return index

    drags, compared = [], []
    start, last = 205, 0
    names = ["rest", "lift", *(f"drag-{i}" for i in range(8)), "release"]
    for index, (name, event) in enumerate(zip(names, info["events"], strict=True)):
        command = np.array(event["times"])
        end = (105 if index % 2 == 0 else 205) if name.startswith("drag") else 205
        assert event["name"] == name and event["from"] == start and event["to"] == end
        assert last <= command[0] <= command[-1] <= event["end"] - 380
        held = sample(event["end"] - 10)
        expected_width = 19 if name in ("rest", "release") else 26
        assert abs(center[held] - end) <= 1 and abs(width[held] - expected_width) <= 1, (
            folder, name, "unsettled frame", float(center[held]), float(width[held]),
            "sample age ms", round(float(event["end"] - times[held]), 2))
        start, last = end, event["end"]
        if not name.startswith("drag"):
            assert len(command) == 1
            continue
        intervals = np.diff(command)
        assert len(command) == 10 and np.all((intervals >= 15) & (intervals < 60)), (
            folder, name, "invalid command spacing ms", intervals.tolist())
        # Match relative time inside each command interval, then the first 40 ms of settling.
        when = np.r_[np.concatenate([np.linspace(a, b, 4, endpoint=False)
                                     for a, b in zip(command, command[1:])]), command[-1] + np.arange(0, 41, 4)]
        compared.append(center[sample(when)])
        active = center[(times >= command[0]) & (times < command[-1])]
        # The current 272 pt control spans 252 pt between resting centers.
        # Reproduce the original 250 pt measurement grid on archived runs.
        span = 250 if legacy else 252
        step = span / 20
        grid_offset = (active - (180 - span / 2)) / step
        intermediate = int(np.count_nonzero(np.abs(grid_offset - np.rint(grid_offset)) * step > 1))
        if tracking["expects_interpolation"](mode, legacy):
            assert intermediate >= 2, (folder, name, "missing intermediate centers")
        else:
            assert intermediate == 0, (folder, name, "unexpected interpolation")
        shape = width[sample(command[-1] + np.array([32, 60, 155, 205, 440]))]
        if mode == "smooth-reduced":
            assert np.ptp(width[(times >= command[0]) & (times < event["end"])]) <= .5, "reduced thumb animated"
        else:
            assert max(shape[:2]) >= shape[-1] + 1 and min(shape[2:4]) <= shape[-1] - 1, (folder, name, shape)
        drags.append(dict(target_pt=end, intermediate=intermediate, moving_frames=len(active),
                          sampled_width_pt=shape.tolist(), held_center_pt=float(center[held])))
    return np.array(compared), dict(os=info["os"], frames=len(times), value_changes=len(expected),
                                    binding_writes_recorded=len(edits), released_width_pt=final[0], drags=drags)


def verify(root, *, legacy=False):
    runs, summary = {}, {}
    for order in ("first", "reverse"):
        for theme in ("light", "dark"):
            captures = {}
            for mode in MODES:
                path = f"{order}/{theme}/{mode}"
                captures[mode], runs[path] = recording(root/path, theme, mode, legacy=legacy)
                error = np.abs(captures[mode] - captures["swiftui"])
                runs[path]["center_mae_pt"] = round(float(error.mean()), 3)
    assert len({r["os"] for r in runs.values()}) == 1
    for mode in MODES:
        records = [r for path, r in runs.items() if path.endswith("/"+mode)]
        drags = [d for r in records for d in r["drags"]]
        summary[mode] = dict(drags=len(drags), value_changes=sum(r["value_changes"] for r in records),
                             center_mae_pt=round(float(np.mean([r["center_mae_pt"] for r in records])), 3),
                             intermediate=sum(d["intermediate"] for d in drags),
                             moving_frames=sum(d["moving_frames"] for d in drags))
    # The direct comparator requests the same early redraw as smoothing.
    assert summary["smooth"]["center_mae_pt"] < summary["layer"]["center_mae_pt"], "no gain against direct tracking"
    reduced = {theme: recording(root/"reduced"/theme, theme, "smooth-reduced", legacy=legacy)[1] for theme in ("light", "dark")}
    assert all(r["os"] == runs["first/light/swiftui"]["os"] for r in reduced.values())
    result = dict(summary=summary, runs=runs, reduced=reduced)
    if not legacy:
        result.update(double_buffer_tracking="smooth", travel_pt=252)
    return result


def pack(source, dest, result):
    for key in [*result["runs"], *(f"reduced/{theme}" for theme in result["reduced"])]:
        folder = dest/key
        folder.mkdir(parents=True, exist_ok=True)
        for name in ("sections.png", "timeline.json", "settled.png"):
            shutil.copyfile(source/key/name, folder/name)
    assert verify(dest, legacy="double_buffer_tracking" not in result) == result


def travel_strips(root, check):
    # Each row uses the most recently presented frame, retaining repeated positions.
    for theme in ("light", "dark"):
        for mode in ("swiftui", "layer", "smooth"):
            folder = root/"first"/theme/mode
            info = json.loads((folder/"timeline.json").read_text())
            first_leg = info["events"][2]
            assert first_leg["name"] == "drag-0"
            ms = first_leg["times"][0] + np.arange(-20, 220)
            indices = np.searchsorted(info["frames_ms"], ms, side="right") - 1
            assert np.all(indices >= 0)
            with Image.open(folder/"sections.png") as frames:
                strip = np.array(frames.convert("RGB"))[indices, 10:290]
            path = root/f"{theme}-{mode}.png"
            if check:
                with Image.open(path) as saved:
                    assert np.array_equal(strip, np.asarray(saved)), "showcase strip differs from captured rows"
            else:
                Image.fromarray(strip).save(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--pack", type=Path, help="Save the measured RGB row of every frame and final full-window stills")
    args = parser.parse_args()
    result = verify(args.root, legacy=tracking["legacy_tracking"](args.root, args.check_recorded))
    if args.pack:
        pack(args.root, args.pack, result)
    root = args.pack or args.root
    travel_strips(root, args.check_recorded)
    path = root/"results.json"
    if args.check_recorded:
        assert json.loads(path.read_text()) == result
    else:
        path.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result["summary"], indent=2))
