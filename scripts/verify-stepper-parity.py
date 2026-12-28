#!/usr/bin/env python3
"""Regrade compact Stepper behavior, arrow registration and focus on desktop."""
import json
from pathlib import Path
import runpy

import numpy as np

from fixture import read_rgb

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE.parent / "evidence"
ROOT = EVIDENCE / "interaction/stepper"
LATEST = EVIDENCE / "interaction/apple-27/ordered-input/controls/stepper"
stepper = runpy.run_path(str(HERE / "verify-stepper.py"))
windows = runpy.run_path(str(HERE / "verify-windows-components.py"))
ranges = runpy.run_path(str(HERE / "verify-ranges.py"))


def read(path):
    return json.loads(path.read_text())


def arrows(face, theme, scale):
    # Half contrast isolates each chevron despite different desktop background colors.
    gray = face.astype(float).mean(axis=2) * (1 if theme == "dark" else -1)
    assert gray.shape == (24*scale, 20*scale)
    for y in np.split(gray, 2):
        assert np.ptp(y) > 80
        rows, columns = np.nonzero(y > (y.min() + y.max()) / 2)
        yield np.array([columns.mean()+.5, rows.mean()+.5,
                        np.ptp(columns)+1, np.ptp(rows)+1]) / scale


def portable(folder, scale, theme, reference):
    face = read_rgb(folder, "rest")[88*scale:112*scale, 170*scale:190*scale]
    for a, b in zip(arrows(face, theme, scale), arrows(reference, theme, 2), strict=True):
        assert (abs(a-b) <= [.5, .5, 1, 1]).all(), (folder, a, b)


def interruptions():
    report = read(EVIDENCE / "macos/inspection/stepper/replays.json")
    assert report["runs"]["after"]["passed"] == len(report["checks"]) == 24
    for name in ("mouse-blur", "touch-blur", "touch-drag-blur", "touch-repeat-blur"):
        result = report["regressions"][name]["after"]
        assert not result["upper"] and not result["lower"]
    for kind in ("key", "escape", "blur", "cancel", "deactivate"):
        trace = report["repeats"]["touch-repeat-" + kind]
        states = {s["stage"]: (s["value"], s["changes"]) for s in trace}
        assert states["press"] == (5, 0) and states["repeat"] == (6, 1)
        if kind == "cancel":
            assert states["cancel"] == states["final"] == (6, 1)
        else:
            assert states["late-up"] == states["cancelled"] == ((5, 2) if kind == "key" else (6, 1))
            assert next(s for s in trace if s["stage"] == "cancelled")["input"]["args"] == 570


def verify():
    for root in (ROOT, LATEST):
        native = stepper["mac"](root)
        assert native == read(root / "results.json")
        for pair in native.values():
            for key in ("firstRepeatMs", "medianIntervalMs"):
                assert abs(pair["swiftui"]["timing"][key] - pair["gpui"]["timing"][key]) <= 20
    interruptions()
    print("macOS · 56 paired states, AX actions and five interrupted repeats")
    for theme in ("light", "dark"):
        # The portable profile retains the larger SwiftUI 27.2 chevrons.
        mac, reference = stepper["mac_run"](ROOT / theme / "swiftui", theme)
        linux = ROOT / "linux" / theme
        runs = stepper["linux"](linux, theme, archived=True)
        assert runs == read(linux / "results.json")
        # The exit trials start from different values. Compare only the
        # steps with identical starting values and direction on each OS.
        shared = {name: mac["states"][name]["value"] for name in
                  ("rest", "pressed", "released", "down", "blocked-low", "blocked-high", "repeat-end", "restored")}
        for key, run in runs.items():
            assert all(run["states"][name] == v for name, v in shared.items())
            portable(linux / key, run["scale"], theme, reference["rest"])
        win = ROOT / "windows" / theme
        result = windows["verify"]("stepper", win, theme)
        assert result == read(win / "results.json")
        assert all(result["states"][name] == v for name, v in shared.items())
        portable(win, 1, theme, reference["rest"])
        path = ranges["ROOT"] / "windows" / theme
        assert ranges["verify"](path, dark=theme=="dark", archived=True) == read(path / "results.json")
    for scale in ranges["SCALES"]:
        path = ranges["ROOT"] / "x11" / str(scale)
        assert ranges["verify"](path, x11_scale=scale, archived=True) == read(path / "results.json")
    arm = EVIDENCE / "windows/arm64/desktop"
    assert ranges["verify"](arm / "ranges")["observations"] == 33
    assert ranges["verify_touch"](arm / "touch") == 17
    assert ranges["verify_pen"](arm / "pen") == 13
    print("Linux and Windows · 20 chevrons, 140 standalone and 171 linked observations")


if __name__ == "__main__":
    verify()
