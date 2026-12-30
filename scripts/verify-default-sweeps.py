#!/usr/bin/env python3
"""Separate motion direction, backdrop, grid resolution and visible Windows readback."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

BASE = runpy.run_path(str(Path(__file__).with_name("verify-default-fractional.py")))
HERE = BASE["ROOT"] / "sweeps"
ORIGINAL = BASE["HERE"]
AXES = list(BASE["AXES"])
THEMES = BASE["THEMES"]


def rotate(first):
    i = AXES.index(first)
    return AXES[i:] + AXES[:i]


def observations(trace):
    """Grade captured pixels by tag. A missing observation is not proof of a dropped draw."""
    steps = trace["steps"]
    assert [s["hz"] for s in trace["sweeps"]] == [30, 60, 60, 30]
    results = []
    for run in trace["sweeps"]:
        commands, reads = run["commands"], run["reads"]
        assert len(commands) == len(steps) - 1 == 32
        previous = 0
        for start, end in commands:
            assert previous <= start <= end
            previous = end
        previous = last_tag = 0
        seen, delays, intervals = [], [], []
        for start, end, rgb, digest in reads:
            assert previous <= start <= end <= run["settled"]
            tag = (rgb[1] - 16) // 6
            assert last_tag <= tag <= 32 and rgb == BASE["tag"](tag)
            assert digest == steps[tag]["digest"], ("pixels differ", tag)
            if previous:
                intervals.append(end - previous)
            if tag > last_tag:
                delay = end - commands[tag-1][0]
                assert delay >= 0
                seen.append(tag)
                delays.append(delay)
            previous, last_tag = end, tag
        assert last_tag == 32 and run["digest"] == steps[32]["digest"]
        assert np.isfinite(run["settled"]) and run["settled"] - previous >= 80
        results.append(dict(hz=run["hz"], seen=len(seen), reads=len(reads),
                            unseen=sorted(set(range(1, 33)) - set(seen)),
                            p95_input_ms=round(float(np.percentile(np.diff([s for s, _ in commands]), 95)), 3),
                            p95_poll_ms=round(float(np.percentile(intervals, 95)), 3),
                            p95_observed_ms=round(float(np.percentile(delays, 95)), 3)))
    return results


def pack(raw, folder):
    folder.mkdir(parents=True)
    archived = json.loads((ORIGINAL / "capture.json").read_text())
    records = {}
    for first in AXES:
        dest = folder / first
        if first != "x":
            dest.mkdir()
        records[first] = {}
        for theme in THEMES:
            entry = records[first][theme] = {}
            for source in ("apple", "windows"):
                if first == "x" and source == "apple":
                    continue
                source_dir = raw / source / first / theme
                meta, frames = BASE["capture"](source_dir, source, theme)
                order = [BASE["digest"](frame) for frame in frames]
                entry[source] = dict(metadata=meta, order=order)
                if first == "x":
                    assert order == archived[theme][source]["order"]
                    continue
                unique = dict(zip(order, frames, strict=True))
                Image.fromarray(np.concatenate(list(unique.values()))).save(dest / f"{theme}-{source}.png")
    (folder / "capture.json").write_text(json.dumps(records, separators=(",", ":")) + "\n")


def box(frame):
    """Average the four 2× samples in each 1× pixel, preserving fractional values."""
    n, h, w, c = frame.shape
    return frame.reshape(n, h//2, 2, w//2, 2, c).mean((2, 4))


def check(folder):
    records = json.loads((folder / "capture.json").read_text())
    archived = json.loads((ORIGINAL / "capture.json").read_text())
    assert set(records) == set(AXES)
    binary = records["x"]["light"]["windows"]["metadata"]["binary"]
    results = {}
    for first in AXES:
        axes = rotate(first)
        for theme in THEMES:
            item = records[first][theme]
            if first == "x":
                item["apple"] = archived[theme]["apple"]
                assert item["windows"]["order"] == archived[theme]["windows"]["order"]
            win = item["windows"]["metadata"]
            native = item["apple"]["metadata"]
            assert native["axes"] == axes and native["os"] == archived[theme]["apple"]["metadata"]["os"]
            BASE["conditions"](native, theme, True, axes=axes)
            assert win["first"] == first and win["binary"] == binary
            result = dict(settled=BASE["timing"](win, theme, False), continuous=observations(win))
            images = {k: BASE["read"](ORIGINAL if first == "x" else folder / first,
                                     k, theme, item[k]["order"]) for k in ("apple", "windows")}
            for col, axis, color in zip(AXES, axes, BASE["MOTION"]["COLORS"], strict=True):
                a, b = images["windows"][col], images["apple"][col]
                BASE["trajectory"](a, axis, False)
                BASE["trajectory"](b, axis, True)
                result[color] = dict(axis=axis)
                for grid, actual, reference in (("original", a, b), ("pixel", box(a), box(b))):
                    result[color][grid] = {str(s): BASE["response"](actual, reference, s) for s in (1, 2, 4)}
            results[f"{theme}-{first}"] = result
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--folder", type=Path, default=HERE)
    args = parser.parse_args()
    if not __debug__ or (args.pack and args.folder.exists()):
        parser.error("Enable assertions and use a fresh --folder when packing")
    if args.pack:
        pack(args.pack, args.folder)
    results = check(args.folder)
    output = args.folder / "results.json"
    if args.pack:
        output.write_text(json.dumps(results, indent=2) + "\n")
    assert results == json.loads(output.read_text())
    for name, trial in results.items():
        print(name, "observed changes", [s["seen"] for s in trial["continuous"]])
