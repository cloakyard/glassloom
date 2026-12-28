#!/usr/bin/env python3
"""Grade six desktop gradient fills, their updates and decorative host behavior."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np

HOST = runpy.run_path(str(Path(__file__).with_name("verify-shape-parity.py")))
GRADE = HOST["load"]("gradients")
WINDOW = HOST["load"]("windows-drawing")
CAPTURES = GRADE["REFERENCE"]
ACCESS = HOST["PROOF"]
READ = HOST["read"]
KINDS = {"linear": ("horizontal", "diagonal"), "radial": ("radial", "ring"),
         "angular": ("angular", "partial")}


def seam_distances(error, state, tile):
    """Check the 1× exception only near the expected seam ray or its origin."""
    assert error.shape == (224, 320, 3)
    y, x = np.nonzero(error.max(axis=2) > 60)
    # Pixel centers on the common 2× grid, converted to points. SwiftUI's
    # angle is defined on a unit square, then stretched into the 160×112 box.
    shifted = state == "shifted"
    x = (x + .5) / 2 - (40 if shifted else 80)
    y = (y + .5) / 2 - (84 if shifted else 56)
    # The partial sweep runs 45° to 285°. Its two endpoint colors meet
    # halfway across the remaining 120° gap.
    angle = np.radians(345 if tile == "partial" else (-45 if shifted else 0))
    u, v = 160 * np.cos(angle), 112 * np.sin(angle)
    t = np.maximum(0, (x*u + y*v) / (u*u + v*v))
    distances = np.hypot(x - t*u, y - t*v)
    # One source pixel on either side of the seam. At the pole the angular
    # coordinate is singular, so grade its immediate 2 pt disk separately.
    pole = np.hypot(x, y) <= 2
    assert np.all(distances[~pole] <= 1), (state, tile, "outlier away from the seam")
    return distances, pole


def delta(native, trial, state, name):
    # Compare the signed changes, so equal magnitude in the wrong direction
    # cannot pass. Require a visible change even if both frames went stale.
    def change(frames):
        return frames[state][name] - frames["standard"][name]

    reference, observed = change(native), change(trial)
    for image in (reference, observed):
        assert (np.abs(image).max(axis=2) > 10).mean() > .5, (state, name, "stale")
    error = float(np.abs(reference - observed).mean())
    assert error <= (2 if state == "shifted" else 4), (state, name, error)
    return error


def grade(native, trial, scale, recorded=None):
    # Preserve the original per-tile limits on mean, p99, peak and seam count.
    scores = GRADE["compare"](native, trial, scale)
    assert scores["score"]["restored"]
    if recorded is not None:
        for key in ("states", "score"):
            assert scores[key] == recorded[key], key
    native, trial = ({s: dict(GRADE["tiles"](image)) for s, image in frames.items()}
                     for frames in (native, trial))
    result = {}
    states = scores["states"]
    for kind, names in KINDS.items():
        result[kind] = {
            "opaque": max(states[s][n]["mae"] for s in ("standard", "shifted") for n in names),
            "alpha": max(states["translucent"][n]["mae"] for n in names),
            "peak": max(row[n]["peak"] for row in states.values() for n in names),
        }
        for state in ("shifted", "translucent"):
            worst = max(delta(native, trial, state, name) for name in names)
            result[kind][state + "_delta"] = round(worst, 3)
    if scale == 1:
        distances = [seam_distances(abs(native[s][n] - trial[s][n]), s, n)
                     for s in GRADE["STATES"] for n in KINDS["angular"]]
        result["angular"]["max_outliers_per_tile"] = max(len(d) for d, _ in distances)
        result["angular"]["max_near_pole_per_tile"] = max(int(p.sum()) for _, p in distances)
        outside = max(d[~p].max(initial=0) for d, p in distances)
        result["angular"]["max_seam_distance_pt"] = round(float(outside), 3)
    return result


def decorations():
    source = (HOST["ROOT"] / "crates/glassloom/src/gradient.rs").read_text()
    render = source.split("impl RenderOnce for GlassGradient {", 1)[1].split("#[cfg(test)]", 1)[0]
    assert "surface(Fill::Ramp(" in render and "canvas(" in render and "w.paint_image(" in render
    assert "insert_hitbox" not in render
    HOST["check_decorations"](render)
    for app in ("swiftui", "gpui"):
        record = READ(ACCESS / f"mac/gradients-{app}.json")
        assert record["os"] == "Version 27.3.1 (Build 26C91)"
        HOST["check_window"](record, app == "swiftui", "gradients")


def check(theme, repeat):
    inspect = GRADE["inspect"]
    folder = CAPTURES / theme
    reference = GRADE["mac_conditions"](folder, theme, GRADE["STATES"])
    native = inspect(folder / "swiftui", 2, theme)
    metal = inspect(folder / "gpui", 2, theme, True)
    mac = READ(CAPTURES / "results.json")[theme]
    assert mac["os"] == reference["os"]
    results = {"mac": grade(native, metal, 2, mac)}
    current = READ(CAPTURES.parents[1] / "performance/gradient-raster/macos.json")[theme]
    assert current["os"] == "Version 27.3.1 (Build 26C91)"
    assert current["states"] == mac["states"] and current["score"] == mac["score"]
    if repeat:
        GRADE["mac_conditions"](repeat / theme, theme, GRADE["STATES"])
        for app, archived in (("swiftui", native), ("gpui", metal)):
            fresh = inspect(repeat / theme / app, 2, theme, app == "gpui")
            for state, image in archived.items():
                assert np.array_equal(image, fresh[state]), (theme, app, state, "changed pixels")

    linux = CAPTURES / "linux" / theme
    recorded = READ(linux / "results.json")
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            run = f"{backend}-{scale}"
            tree = ACCESS / "linux" / theme / run / "gradients"
            HOST["linux_frames"](tree, backend, "gradients", theme, scale, GRADE)
            trial = inspect(linux / run, scale, theme)
            results[run] = grade(native, trial, scale, recorded[run])

    win = ACCESS / "windows" / f"gradients-{theme}"
    access = WINDOW["check_window"]("gradients", win, GRADE["STATES"], [560, 360], require_access=True)
    recorded = READ(win / "results.json")
    assert recorded["automation"] == access
    trial = inspect(win, 1, theme)
    results["windows"] = grade(native, trial, 1, recorded)
    archive = inspect(CAPTURES / "windows" / theme, 1, theme)
    for state, image in archive.items():
        assert np.array_equal(image, trial[state]), (theme, "windows", state)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare-mac", type=Path, help="additional scripts/compare-gradients capture")
    parser.add_argument("--json", action="store_true", help="print report instead of checking the saved metrics")
    args = parser.parse_args()
    decorations()
    report = {theme: check(theme, args.compare_mac) for theme in HOST["THEMES"]}
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        assert report == READ(ACCESS.parent / "gradients/results.json")
        print("Desktop gradients · 288 tiles, 144 signed updates, 36 accessibility trees")
        if args.compare_mac:
            print("Additional Mac run · all 16 normalized images matched the archive")
