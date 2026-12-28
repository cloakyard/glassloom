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
LATE = ("reveal", "after-switch", "after-menu", "immediate")
PAIRED = (*MIXED, "reveal", "after-switch", "immediate")
DESKTOPS = ("x11-1", "x11-2", "wayland-1", "wayland-2")


def states(case):
    if case == "immediate":
        return ("rest", "added", "opened", "held", "end")
    if case in LATE:
        return ("rest", "added", "removed", "again", "opened", "held", "end")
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


def collect(root, previous, cases=CASES):
    rows = {}
    for desktop in DESKTOPS:
        for case in cases:
            folder = root/desktop/case
            frames = {name: read(folder/f"{name}.png") for name in states(case)}
            row = receipt(folder, frames)
            # The original archived builds kept a full-window snapshot even
            # across frames without any lenses. New runs must drop that image.
            row["release_idle_images"] = True
            if case in ("switch", "excluded"):
                # These fixtures opt the menu into the solid, paired label.
                row["trigger_ink_alpha"] = 216
            if previous and case in PAIRED:
                old = previous/desktop/case
                row["previous"] = receipt(old, {n: read(old/f"{n}.png") for n in states(case)})
            Image.fromarray(np.vstack(list(frames.values()))).save(root/f"{desktop}-{case}.png")
            rows[f"{desktop}/{case}"] = row
    return rows


def check_trace(trace, case, scale, previous=False, release_idle_images=False):
    """Check build and input order separately from latency."""
    if case == "excluded":
        assert not trace, ("unexpected work for excluded controls", trace)
        return
    events = [re.sub(r" (launch|build|submit)_us=[0-9]+$", "", line) for line in trace]
    lifted = "glass-pipeline ordinary=false"
    surface = "glass-pipeline ordinary=true"
    menu, switch = "action menu", "action switch true"
    ready = ["glass-ready true", f"glass-target {360*scale}x{340*scale} direct=true"]
    if release_idle_images and case in (*MIXED, *LATE):
        # The menu and switch use glass in two separate bursts. Only the
        # image is recreated. Pipeline and worker order is still checked below.
        targets = [i for i, event in enumerate(events) if event == ready[1]]
        assert len(targets) == 2, (case, "expected two backdrop allocations", events)
        first_action, last_action = (switch, menu) if case in ("reverse", "immediate", "after-switch") else (menu, switch)
        assert targets[0] < events.index(first_action) < targets[1] < events.index(last_action), (case, events)
        if case in ("after-menu", "after-switch", "immediate"):
            assert targets[1] > max(i for i, event in enumerate(events) if event == "action reveal true"), (case, events)
        events.pop(targets[1])
    first = surface if case in ("menu", "after-menu") else lifted
    expected = ["glass-worker", first, "glass-prepared 16x16"]
    if case in LATE:
        if case != "reveal":
            expected += [*ready, menu if case == "after-menu" else switch]
        expected.append("action reveal true")
        if not previous and case != "after-menu":
            expected += ["glass-worker", surface, "glass-prepared 16x16"]
        if case != "immediate":
            expected += ["action reveal false", "action reveal true"]
        if case == "reveal":
            expected += ready
        if previous:
            expected.append(surface)
        if case != "after-menu":
            expected.append(menu)
        if case in ("reveal", "after-menu"):
            expected.append(switch)
    elif case in MIXED:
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


def check_solid_trigger(trigger, theme, alpha):
    # The original recordings used full-strength ink. The current neutral
    # resting fill and 216/255 foreground follow opaque_menu_trigger_colors.
    assert alpha in (216, 255)
    dark = theme == "dark"
    face = np.array([70, 70, 72] if dark else [225, 225, 228])
    ink = np.rint(face + ((255 if dark else 0) - face) * (alpha / 255))
    assert np.all(trigger == face, axis=-1).mean() > .5, "wrong solid trigger face"
    assert np.all(trigger == ink, axis=-1).sum() >= 4, "wrong solid trigger ink"


def check_pixels(frames, case, scale, theme, trigger_ink_alpha=255):
    rest = frames["rest"]
    trigger_area = np.s_[78*scale:102*scale, 134*scale:226*scale]
    trigger = frames.get("added", rest)[trigger_area]
    if case in LATE:
        hidden = np.s_[258*scale:282*scale, 153*scale:207*scale] if case == "after-menu" else trigger_area
        assert not np.array_equal(rest[hidden], frames["added"][hidden]), "control did not appear"
        if case != "immediate":
            assert np.array_equal(rest[hidden], frames["removed"][hidden]), "control did not disappear"
            assert np.array_equal(frames["added"], frames["again"]), "control changed on repeated reveal"
    if case in ("switch", "excluded"):
        check_solid_trigger(trigger, theme, trigger_ink_alpha)
    else:
        assert (trigger.max() == 255) == (theme == "dark"), (case, "trigger appearance")
    if case == "excluded":
        return
    panel = np.s_[122*scale:176*scale, 136*scale:238*scale]
    assert not np.array_equal(rest[panel], frames["opened"][panel]), "unchanged menu"
    assert np.array_equal(rest[panel], frames["end"][panel]), "menu still open"
    # Sample inside the thumb, away from the captured Sway pointer.
    left, right = (270*scale, 165*scale), (270*scale, 193*scale)
    before_switch = frames["added"] if case == "after-menu" else rest
    assert before_switch[left].min() == 255 and before_switch[right].min() < 245, "switch did not start off"
    assert frames["held"][left].min() < 245, "missing switch lift"
    assert frames["end"][right].min() == 255, "switch did not turn on"


def check_immediate(events, previous):
    assert events["visible_to_press_ms"] >= 0
    assert events["workers_before_press"] == (1 if previous else 2)
    assert 1 <= events["prepared_before_press"] <= events["workers_before_press"]


def grade(root, theme, rows, cases=CASES):
    assert set(rows) == {f"{d}/{c}" for d in DESKTOPS for c in cases}
    paired = any("previous" in row for row in rows.values())
    timings = {b: [] for b in ("x11", "wayland")}
    if "immediate" in cases:
        timings["immediate"] = []
    for key, row in rows.items():
        desktop, case = key.split("/")
        backend, n = desktop.split("-")
        scale = int(n)
        check_trace(row["trace"], case, scale, release_idle_images=row.get("release_idle_images", False))
        atlas = read(root/f"{desktop}-{case}.png")
        names = states(case)
        assert atlas.shape == (len(names)*340*scale, 360*scale, 3), key
        frames = dict(zip(names, np.vsplit(atlas, len(names)), strict=True))
        assert row["hashes"] == {k: sha256(v.tobytes()).hexdigest() for k, v in frames.items()}, key
        check_pixels(frames, case, scale, theme, row.get("trigger_ink_alpha", 255))
        assert ("previous" in row) == (paired and case in PAIRED), key
        if case == "excluded":
            assert not row["events"]
        else:
            assert row["events"]["menu_ms"] > 0
        if case == "immediate":
            check_immediate(row["events"], False)
        if "previous" in row:
            old = row["previous"]
            check_trace(old["trace"], case, scale, previous=True)
            assert old["hashes"] == row["hashes"], (key, "settled pixels changed")
            assert old["events"]["menu_ms"] > 0
            if case == "immediate":
                check_immediate(old["events"], True)
            group = "immediate" if case == "immediate" else backend
            timings[group].append((old["events"]["menu_ms"], row["events"]["menu_ms"]))
    return {b: dict(pairs=len(times), faster=sum(after < before for before, after in times),
                    median_ms=[round(median(column), 2) for column in zip(*times)])
            for b, times in timings.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("theme", choices=("light", "dark"))
    parser.add_argument("--late", action="store_true", help="reveal a second control on a later frame")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--previous", type=Path, help="same fixture against the preceding renderer")
    modes.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    cases = LATE if args.late else CASES
    path = args.root/"results.json"
    if args.check_recorded:
        saved = json.loads(path.read_text())
        summary = grade(args.root, args.theme, saved["windows"], cases)
        assert summary == saved["summary"]
    else:
        windows = collect(args.root, args.previous, cases)
        summary = grade(args.root, args.theme, windows, cases)
        path.write_text(json.dumps(dict(summary=summary, windows=windows), indent=2)+"\n")
    print("Verified", len(DESKTOPS)*len(cases), "glass preparation windows", args.theme, summary)
