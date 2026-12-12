#!/usr/bin/env python3
"""Regrade paired menu and switch windows on Linux software Vulkan."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median

import numpy as np
from PIL import Image


CASES = ("both", "reverse", "menu", "switch", "excluded")
MIXED = ("both", "reverse")
DESKTOPS = ("x11-1", "x11-2", "wayland-1", "wayland-2")


def states(case):
    return ("rest",) if case == "excluded" else ("rest", "opened", "held", "end")


def read(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"))


def receipt(folder, frames):
    assert "llvmpipe" in (folder/"vulkan.txt").read_text(), folder
    trace = (folder/"window.log").read_text().splitlines()
    events = (folder/"events.json").read_text().strip()
    first = folder/"initial-first.png"
    if first.exists():
        assert not read(first).any(), ("unexpected initial frame", folder)
    return dict(trace=[line for line in trace if line.startswith(("glass-", "action "))],
                events=json.loads(events) if events else {},
                hashes={k: sha256(v.tobytes()).hexdigest() for k, v in frames.items()},
                initial=sha256(read(folder/"initial.png").tobytes()).hexdigest(),
                black_start=first.exists())


def collect(root, previous):
    rows = {}
    for desktop in DESKTOPS:
        for case in CASES:
            folder = root/desktop/case
            frames = {name: read(folder/f"{name}.png") for name in states(case)}
            row = receipt(folder, frames)
            if previous and case in MIXED:
                old = previous/desktop/case
                row["previous"] = receipt(old, {n: read(old/f"{n}.png") for n in states(case)})
            Image.fromarray(np.vstack(list(frames.values()))).save(root/f"{desktop}-{case}.png")
            rows[f"{desktop}/{case}"] = row
    return rows


def check_trace(trace, case, scale, previous=False):
    """Check build and input order separately from latency."""
    if case == "excluded":
        assert not trace, ("unexpected work for excluded controls", trace)
        return
    events = [re.sub(r" (launch|build|submit)_us=[0-9]+$", "", line) for line in trace]
    lifted = "glass-pipeline ordinary=false"
    surface = "glass-pipeline ordinary=true"
    menu, switch = "action menu", "action switch true"
    ready = ["glass-ready true", f"glass-target {360*scale}x{340*scale} direct=true"]
    expected = ["glass-worker", surface if case == "menu" else lifted, "glass-prepared 16x16"]
    if case in MIXED:
        if not previous:
            expected += [surface, "glass-surface-prepared 16x16"]
        expected += ready
        if case == "reverse":
            expected.append(switch)
        if previous:
            expected.append(surface)
        expected.append(menu)
        if case == "both":
            expected.append(switch)
    elif case == "switch":
        # The opaque menu completes its action before any real glass draw.
        expected += [menu, *ready, switch]
    else:
        expected += [*ready, menu, switch]
    assert events == expected, (case, events, expected)


def check_pixels(frames, case, scale, theme):
    rest = frames["rest"]
    trigger = rest[78*scale:102*scale, 134*scale:226*scale]
    assert (trigger.max() == 255) == (theme == "dark"), (case, "trigger appearance")
    if case == "excluded":
        return
    panel = np.s_[122*scale:176*scale, 136*scale:238*scale]
    assert not np.array_equal(rest[panel], frames["opened"][panel]), "unchanged menu"
    assert np.array_equal(rest[panel], frames["end"][panel]), "menu still open"
    # Sample inside the thumb, away from the captured Sway pointer.
    left, right = (270*scale, 165*scale), (270*scale, 193*scale)
    assert rest[left].min() == 255 and rest[right].min() < 245, "switch did not start off"
    assert frames["held"][left].min() < 245, "missing switch lift"
    assert frames["end"][right].min() == 255, "switch did not turn on"


def grade(root, theme, rows):
    assert set(rows) == {f"{d}/{c}" for d in DESKTOPS for c in CASES}
    paired = any("previous" in row for row in rows.values())
    timings = {b: [] for b in ("x11", "wayland")}
    for key, row in rows.items():
        desktop, case = key.split("/")
        backend, n = desktop.split("-")
        scale = int(n)
        check_trace(row["trace"], case, scale)
        atlas = read(root/f"{desktop}-{case}.png")
        names = states(case)
        assert atlas.shape == (len(names)*340*scale, 360*scale, 3), key
        frames = dict(zip(names, np.vsplit(atlas, len(names)), strict=True))
        assert row["hashes"] == {k: sha256(v.tobytes()).hexdigest() for k, v in frames.items()}, key
        check_pixels(frames, case, scale, theme)
        assert ("previous" in row) == (paired and case in MIXED), key
        if case == "excluded":
            assert not row["events"]
        else:
            assert row["events"]["menu_ms"] > 0
        if "previous" in row:
            old = row["previous"]
            check_trace(old["trace"], case, scale, previous=True)
            assert old["hashes"] == row["hashes"], (key, "settled pixels changed")
            assert old["events"]["menu_ms"] > 0
            timings[backend].append((old["events"]["menu_ms"], row["events"]["menu_ms"]))
    return {b: dict(pairs=len(times), faster=sum(after < before for before, after in times),
                    median_ms=[round(median(column), 2) for column in zip(*times)])
            for b, times in timings.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("theme", choices=("light", "dark"))
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--previous", type=Path, help="same fixture against the preceding renderer")
    modes.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    path = args.root/"results.json"
    if args.check_recorded:
        saved = json.loads(path.read_text())
        summary = grade(args.root, args.theme, saved["windows"])
        assert summary == saved["summary"]
    else:
        windows = collect(args.root, args.previous)
        summary = grade(args.root, args.theme, windows)
        path.write_text(json.dumps(dict(summary=summary, windows=windows), indent=2)+"\n")
    print("Verified 20 glass preparation windows", args.theme, summary)
