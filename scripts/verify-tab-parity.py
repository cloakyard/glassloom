#!/usr/bin/env python3
"""Check tab selection against SwiftUI and regrade the separate keyboard and motion traces."""
import argparse
import json
from pathlib import Path
import runpy
import statistics

import numpy as np

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE.parent / "evidence"
PROOF = EVIDENCE / "verification/tabs"
WINDOWS = runpy.run_path(str(HERE / "verify-windows-navigation.py"))
NAV = WINDOWS["study"]
ATLAS = runpy.run_path(str(HERE / "verify-atlas.py"))
ENGINES = {"chromium", "firefox", "webkit"}
THEMES = ("light", "dark")


def read(path):
    return json.loads(path.read_bytes())


def travel(folder, scale, metal=False):
    """Read signed displacement of the selected fill between settled pointer states."""
    def strip(step):
        image = NAV["read"](folder / f"{step}.png", scale, metal)
        # Above the label. The broadest contiguous change excludes the shadow and seams.
        return np.median(image[4*scale:6*scale, 220*scale:400*scale], axis=(0, 2))

    def center(delta):
        x = np.flatnonzero(delta > 7)
        run = max(np.split(x, np.flatnonzero(np.diff(x) > 1)+1), key=len)
        assert 60 <= len(run)/scale <= 80, (folder, len(run))
        return (run[0]+run[-1]+1)/(2*scale)

    assert np.array_equal(strip("expanded"), strip("reselect")), folder
    result = []
    for before, after in (("restore", "folders"), ("reselect", "library"), ("library", "retained")):
        change = strip(after) - strip(before)
        result.append(center(change) - center(-change))
    assert result[0] > 0 and result[0] == -result[1] == result[2], (folder, result)
    return np.array(result)


def flat():
    root = NAV["REFERENCE"]
    errors = []
    distances = []
    for theme in THEMES:
        pair = NAV["mac"](root, theme)
        reference = pair["swiftui"]
        assert pair["os"].startswith("Version 27.")
        windows = WINDOWS["windows"](root / "windows" / theme, theme)
        linux = NAV["linux"](root / "linux" / theme, theme)
        for trial in [pair["gpui"], windows["windows"], *linux.values()]:
            score = NAV["compare"](reference, trial)
            assert score["states"] == 17 and score["matched_events"] == 12
            errors.append(score["max_tab_sample_error"])
        native_travel = travel(root/theme/"swiftui", 2)
        runs = [(root/theme/"gpui", 2, True), (root/"windows"/theme, 1, False)]
        runs.extend((root/"linux"/theme/name, int(name[-1]), False) for name in linux)
        for directory, scale, metal in runs:
            delta = abs(travel(directory, scale, metal) - native_travel)
            assert max(delta) <= 3, (directory, delta)
            distances.extend(delta)
        # Comparing selected role and name independently from changes in the visible page.
        folder = root / "focus/keyboard-on" / theme / "swiftui"
        states = WINDOWS["focus_states"](True)
        native = WINDOWS["focus_run"](folder, theme, native=True, keys_work=True)
        for step, (tab, *_) in states.items():
            label = ("Library", "Folders")[tab]
            assert native["states"][step]["selected"] == label
            assert windows["focus_windows"]["states"][step]["selected"] == label
            if step in ("folders", "library", "retained", "reselect"):
                assert native["states"][step]["focus"][0] == "AXWindow"
                assert windows["focus_windows"]["states"][step]["focus"][0] == "Window"
    assert len(errors) == 12
    print(f"Flat tab selection: {len(errors)*17} states, maximum sample error {max(errors)}/255")
    print(f"Pointer endpoints: {len(distances)} switches, maximum travel error {max(distances)} pt")


def focus_rim(frame, scale, step, names, selected, options):
    """Measure the active-only border separately from the solid blue selection."""
    expected = ATLAS["until"](step, ("start", False), ("route", True), ("inline", False),
                              ("compactweather", True), ("focus", False))
    mini = "Mini" in options
    centers, span = ([82, 188, 298, 405], 96) if mini else ([108, 269, 435, 595], 150)
    if "Hide" in options:
        centers, span = [189, 515], 313
    target = centers[names.index(selected)]
    bar = ATLAS["crop"](frame, scale, (0, 458, 457 if mini else 674, 490))
    # Sample top and bottom independently. Exclude text and the inline accessory.
    for edge in (bar[:3*scale], bar[-3*scale:]):
        _, x = np.where(ATLAS["mask"](edge, [185, 231, 255]))
        if not expected:
            assert not x.size, (step, "unexpected focus rim")
            continue
        assert x.size >= 1.7*span*scale**2, (step, "incomplete focus rim")
        assert abs((x.max()-x.min()+1)/scale - span) <= 2, (step, "rim width")
        center = (x.min()+x.max()+1)/(2*scale)
        assert abs(center - target) <= 2, (step, selected, center, target)
    return expected


def grouped():
    # The original 53-step Atlas recording used a solid highlight. Read
    # those exact pixels and compare the Linux AT-SPI state independently.
    focused = observations = faces = 0
    keys = {"weather": "right", "tides": "right", "wrap": "right", "back": "left",
            "first": "home", "last": "end", "swapped": "right", "return": "left",
            "compacttides": "right", "compactwrap": "right"}
    lines = (HERE.parent / "ports/atlas.steps").read_text().splitlines()
    events = {line.split(":")[0]: line.split(":")[-1] for line in lines}
    assert all(events[step] == key for step, key in keys.items())
    for host in ("mac", "windows", "linux"):
        base = ATLAS["ARCHIVE"] / host
        runs = [(name, scale) for name in ("x11", "wayland") for scale in (1, 2)]
        for path, scale in (runs if host == "linux" else [(host, 1)]):
            folder = base / path / str(scale) if host == "linux" else base
            rows, _ = ATLAS["read_rows"](folder, path, ATLAS["STEPS"])
            inputs = ATLAS["check_edits"](folder)
            active = set()
            for row in rows:
                step = row["state"]
                options = ATLAS["options"](step)
                names = ATLAS["TABS"][:2] if "Hide" in options else ATLAS["TABS"].copy()
                if "Swap" in options:
                    names[:2] = reversed(names[:2])
                selected = ATLAS["TABS"][ATLAS["destination"](step)]
                if host == "linux":
                    focus = ATLAS["check_tree"](row, inputs[step], names, selected, options)
                    observations += 1
                    focused += focus == selected
                if host == "windows":
                    assert row["dpi"] == 96
                frame = ATLAS["rgb"](folder/(step+".png"))[32 if host == "mac" else 0:]
                ATLAS["check_bar"](frame, scale, step, names, selected, options, solid=True)
                rim = focus_rim(frame, scale, step, names, selected, options)
                if host == "linux":
                    assert rim == (focus == selected), (folder, step)
                if rim:
                    active.add(step)
                faces += 1
            assert len(active) == 23 and keys.keys() <= active, folder
    assert (faces, observations, focused) == (318, 212, 92)
    print(f"Atlas: {faces} faces, {observations} AT-SPI states including {focused} focused selections")
    print("Focus rims per run: 23 present including 10 keyboard moves, 30 absent")


def press():
    for device, count in (("iPhone", 181), ("iPad", 179)):
        study = read(EVIDENCE / f"interaction/apple-27/tabs/{device}-press.json")
        assert study["conditions"]["os"] == "Version 27.3 (Build 24C64)"
        assert study["builds"]["after"]["engine"] == "webkit"
        frames = [row for row in study["observations"] if "omit" not in row]
        summary = study["summary"]["all"]
        assert count == len(frames) == summary["used"] and len(study["observations"]) == summary["total"]
        assert {row["theme"] for row in frames} == set(THEMES)
        for label in ("before", "after"):
            for axis, metric in enumerate(("centerMAE", "widthMAE")):
                error = statistics.mean(abs(row["native"][axis]-row[label][axis]) for row in frames)
                assert abs(error-summary[label][metric]) < .001, (device, label, metric, error)
        assert summary["after"]["centerMAE"] < summary["before"]["centerMAE"]
        print(device, len(frames), "matched SwiftUI press samples", summary["after"])


def state(key, changes, focus=None):
    panel = {"library": "shelf", "folders": "files", "saved": "items"}[key]
    return dict(active=key, focus=focus or key, panels=[panel], stops=[key], changes=changes)


def web(report):
    old = read(PROOF / "before.json")
    assert set(report) == set(old) == ENGINES
    speech = read(EVIDENCE / "web/atlas-access.json")["browsers"]
    for engine in ENGINES:
        for step, title in (("forecast", "Weather"), ("tides", "Tides"), ("wrap", "Notes"), ("reverse", "Tides")):
            event = speech[engine]["steps"][step]
            assert event["target"] == title and any(title in word for word in event["utterances"])
        for theme in THEMES:
            now = report[engine][theme]
            for layout in ("flat", "dock"):
                assert old[engine][theme][layout] == dict(held=state("saved", ["folders", "saved"]),
                                                          next=state("saved", []))
                assert now[layout] == dict(held=state("folders", ["folders"], "saved"),
                                           next=state("saved", ["saved"])), (engine, theme, layout)
            replay = now["navigation"]
            assert len(replay["boxes"]) == 3
            assert all(b["width"] >= 44 and b["height"] >= 44 for b in replay["boxes"])
            assert replay["preview"] == replay["settled"] == "library"
            expected = {
                "entry": "library", "next": "folders", "reselect": "folders",
                "fallback": "library", "blocked": "library", "skip": "saved", "wrap": "library",
                "mirrored": "folders", "end": "saved", "home": "library", "badge": "saved",
                "hold": "saved", "release": "library", "cancel": "library",
            }
            silent = {"entry", "reselect", "fallback", "blocked", "hold", "cancel"}
            assert list(replay["result"]) == list(expected)
            for step, key in expected.items():
                assert replay["result"][step] == state(key, [] if step in silent else [key]), (engine, theme, step)
    print("Web: 12 held Return and re-press comparisons,", len(expected)*6, "dock states, 12 Orca steps")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with Python assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", type=Path, default=PROOF / "after.json")
    args = parser.parse_args()
    flat()
    grouped()
    press()
    web(read(args.web))
