#!/usr/bin/env python3
"""Measure parent and both child offsets independently from native window captures."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np

SCRIPTS = Path(__file__).resolve().parent
SCROLL = runpy.run_path(str(SCRIPTS / "verify-scroll-glass.py"))
PLAN = json.loads((SCRIPTS.parent / "reference/interaction/nested-scroll-input.json").read_text())
ARCHIVE = SCRIPTS.parent / "evidence/interaction/scroll-glass/nested"
PAGE = [51, 33, 68, 45, 52, 73, 39, 51]
COLUMN = [31, 44, 24, 49, 37, 39]
RAIL = [47, 78, 52, 42, 41]
# These are the only steps affected by the measured SwiftUI diagonal gain.
DIAGONALS = {"rail-diagonal-up-page", "rail-diagonal-along", "rail-small-diagonal", "rail-small-tie", "rail-opposed"}


def register(strip, lengths, scale):
    pattern = np.repeat(SCROLL["RGB"][:len(lengths)], np.array(lengths)*scale, axis=0)
    n = len(strip)
    trim = 6*scale  # Window corners and viewport boundaries.
    valid = [i for i in range(len(pattern)-n+1)
             if np.abs(strip[trim:-trim] - pattern[trim+i:n-trim+i]).max() <= 3]
    assert len(valid) == 1, ("ambiguous or unregistered band profile", valid)
    return valid[0]/scale


def offsets(image, scale):
    page = register(image[:, 494*scale], PAGE, scale)
    y = round((104-page)*scale)
    column = register(image[y:y+144*scale, 32*scale], COLUMN, scale)
    rail = register(image[120*scale, 252*scale:432*scale], RAIL, scale)
    return [page, column, rail]


def measure(folder, theme, plan, *, app=None, backend=None, scale=2, before=False):
    info = json.loads((folder/"input.json").read_text())
    assert info["scale"] == scale
    if app:
        assert info["key"] and info["active"] and all(not info[k] for k in
            ("reduceMotion", "reduceTransparency", "increaseContrast"))
        expected = "NSAppearanceNameAqua" if theme == "light" else "NSAppearanceNameDarkAqua"
        assert info["appearance"] == expected
        # The original light baseline predates the separate system-event path.
        assert info.get("dispatch", "view" if before else None) in ("view", "system")
    else:
        assert info["backend"] == backend and "llvmpipe" in (folder/"vulkan.txt").read_text().lower()
    assert len(info["events"]) == len(plan)
    read = SCROLL["read_image"]
    first = read(folder/"start.png", scale, app == "gpui")
    readings = {"start": offsets(first, scale)}
    assert readings["start"] == [0, 0, 0]
    for event, step in zip(info["events"], plan):
        assert (event["stage"], event["x"], event["y"]) == (step["stage"], step["x"], 163)
        if app:
            assert (event["dx"], event["dy"]) == (step["dx"], step["dy"]) and event["receiver"]
            if info.get("dispatch") == "system":
                delivered = event["delivered"]
                assert delivered["count"] == 1 and delivered["phase"] == delivered["momentum_phase"] == 0
                assert (delivered["dx"], delivered["dy"]) == (step["dx"], step["dy"])
                assert abs(delivered["x"]-step["x"]) < 1 and abs(delivered["y"]-163) < 1
        else:
            delta = step["dx"] or step["dy"]
            assert event["axis"] == ("h" if step["dx"] else "v") and event["sign"] * -78 == delta
        image = read(folder/(step["stage"] + ".png"), scale, app == "gpui")
        readings[step["stage"]] = offsets(image, scale)
    delta = np.abs(first.astype(np.int16) - image).max(axis=2)
    # Exclude the cursor and rounded window corners. SwiftUI's Regular capsule
    # can settle a few sRGB levels differently at its rim after a return.
    interior = np.zeros(delta.shape, dtype=bool)
    margin = 20*scale
    interior[margin:-margin, margin:-margin] = True
    rim = np.zeros_like(interior)
    for x in (44, 274):
        rim[142*scale:184*scale, (x-1)*scale:(x+113)*scale] = True
    assert not delta[interior & ~rim].any(), ("backdrop did not restore", folder)
    lens = delta[interior & rim]
    restoration = {"changed_pixels": int(np.count_nonzero(lens)), "max_channel_delta": int(lens.max())}
    assert restoration["max_channel_delta"] <= (3 if app == "swiftui" else 0), (folder, restoration)
    return readings, info.get("dispatch", "view" if app else backend), restoration


def mac(root, notches, before):
    plan = PLAN["notches" if notches else "precise"]
    results = {}
    for theme in (("light",) if before else ("light", "dark")):
        pair = {}
        dispatch, restored = set(), {}
        for app in ("swiftui", "gpui"):
            pair[app], route, restored[app] = measure(root/theme/"forward"/app, theme, plan, app=app, before=before)
            dispatch.add(route)
        assert len(dispatch) == 1
        ref = pair["swiftui"]
        assert ref["inner-first"] == [0, 78 if notches else 20, 0]
        assert ref["inner-overrun"] == [0, 80, 0]
        assert ref["inner-edge"] == [60 if notches else 20, 80, 0]
        assert ref["rail-across"] == [60 if notches else 20, 0, 78 if notches else 20]
        diffs = [step["stage"] for step in plan if ref[step["stage"]] != pair["gpui"][step["stage"]]]
        if before:
            assert "inner-first" in diffs and pair["gpui"]["inner-first"] == [20, 20, 0]
        else:
            assert set(diffs) <= (set() if notches else DIAGONALS), (theme, diffs)
            for stage in diffs:
                assert ref[stage][1:] == pair["gpui"][stage][1:], stage
                held = stage in ("rail-diagonal-up-page", "rail-diagonal-along")
                assert (ref[stage][0], pair["gpui"][stage][0]) == ((60, 52) if held else (16, 8)), stage
            if not notches:
                assert ref["bare-diagonal"] == pair["gpui"]["bare-diagonal"] == [8, 0, 0]
        results[theme] = {**pair, "return_lenses": restored, "dispatch": dispatch.pop(), "compared": len(plan), "mismatches": diffs}
    return results


def linux(root, theme, reference):
    # Re-read SwiftUI pixels for the same signed displacement as a Linux notch.
    native, _, _ = measure(reference/theme/"forward/swiftui", theme, PLAN["notches"], app="swiftui")
    results = {}
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            name = f"{backend}-{scale}"
            readings, _, restoration = measure(root/name, theme, PLAN["notches"], backend=backend, scale=scale)
            assert readings == native, (name, {k: (readings[k], v) for k,v in native.items() if readings[k] != v})
            results[name] = {"compared": len(PLAN["notches"]), "positions": readings, "return_lenses": restoration}
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--linux", choices=("light", "dark"))
    group.add_argument("--before", action="store_true")
    group.add_argument("--notches", action="store_true")
    parser.add_argument("--reference", type=Path, default=ARCHIVE/"notches")
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    report = linux(args.root, args.linux, args.reference) if args.linux else mac(args.root, args.notches, args.before)
    path = args.root/"results.json"
    if args.check_recorded:
        assert json.loads(path.read_text()) == report, path
    else:
        path.write_text(json.dumps(report, indent=2) + "\n")
    print("Nested wheel positions verified:", args.root)
