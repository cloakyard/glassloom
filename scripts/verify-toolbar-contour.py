#!/usr/bin/env python3
"""Compare both visible toolbar edges between the AX button centers at matched positions."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence/interaction"
BASELINE = EVIDENCE / "library-toolbar-drag/calibrated"
ARCHIVE = EVIDENCE / "library-toolbar-capsule"
PHASES = ("rest", "pressed", "dragged", "outside", "cancelled", "outside-again", "reentered", "committed")


def profile(image, left, right, y, scale, theme):
    # Compare homologous columns even when the apps space their buttons differently.
    fractions = np.linspace(0.1, 0.9, 65)
    columns = np.floor((left + fractions * (right - left)) * scale).astype(int)
    gray = np.asarray(image.convert("L"), dtype=int)
    edges = []
    for direction in (1, -1):
        outer = round((y - direction * 23) * scale)
        rows = outer + direction * np.arange(16 * scale)
        delta = np.abs(gray[np.ix_(rows, columns)] - gray[outer, columns])
        # Compare to the local exterior. The thin dark line on light chrome has
        # less contrast than the bright crest on dark chrome.
        visible = delta >= (3 if theme == "light" else 12)
        assert visible.any(axis=0).all(), "missing outer edge"
        edges.append((rows[visible.argmax(axis=0)] + 0.5) / scale - y)
    return np.array(edges)


def captures(root, theme, app, baseline=False):
    folder = root / theme / app
    events = json.loads((folder / "observations.json").read_text())
    assert events["appearance"] == theme
    assert not any(events[k] for k in ("increaseContrast", "reduceMotion", "reduceTransparency"))
    right, y = events["center"]
    if baseline:
        # The earlier drag replay recorded only Next. Both AX rectangles are
        # available for the same 680 pt layout in the library window study.
        layout = EVIDENCE / "library" / theme / app / "observations.json"
        buttons = json.loads(layout.read_text())["states"][0]["buttons"]
        x, top, w, h = buttons["Next"]["rect"]
        assert [x+w/2, top+h/2] == [right, y]
        x, top, w, h = buttons["Previous"]["rect"]
        left, previous_y = x+w/2, top+h/2
    else:
        left, previous_y = events["previous_center"]
    assert previous_y == y and left < right
    assert [row["state"] for row in events["states"]] == list(PHASES)
    curves, crops = {}, {}
    for row in events["states"]:
        name, scale = row["state"], row["scale"]
        assert scale == 2 and row["translation_pt"] == [0, 0]
        with Image.open(folder / (name + ".png")) as image:
            assert image.size == tuple(v*scale for v in row["size"])
            curves[name] = profile(image, left, right, y, scale, theme)
            middle = round((left + right) * scale / 2)
            center_y = round(y * scale)
            crops[name] = image.convert("RGB").crop((middle-44*scale, center_y-23*scale,
                                                     middle+44*scale, center_y+23*scale))
    return curves, crops


def compare(reference, candidate):
    errors = np.abs(reference - candidate)
    middle = reference.shape[1] // 2
    return dict(native_midpoint_pt=reference[:, middle].tolist(),
                glassloom_midpoint_pt=candidate[:, middle].tolist(),
                max_midpoint_error_pt=float(errors[:, middle].max()),
                max_edge_error_pt=float(errors.max()),
                mean_edge_error_pt=round(float(errors.mean()), 3))


def compare_resting_frames(root, theme, windows):
    """Independent full-window frames at the start and end of the motion replay."""
    app = root / "motion/mac" / theme / "swiftui"
    native_axes = json.loads((root / "mac" / theme / "swiftui/observations.json").read_text())
    left, y = native_axes["previous_center"]
    right, _ = native_axes["center"]
    meta = json.loads((app / "timeline.json").read_text())
    scale = meta["scale"]
    assert [round(right*scale) - 28*scale, round(y*scale) - 24*scale] == meta["crop"]
    profiles = {}
    for phase in ("initial", "returned"):
        with Image.open(app / (phase + ".png")) as image:
            profiles[phase] = profile(image, left, right, y, scale, theme)

    configs = (("windows-96dpi", root / "motion/windows" / theme),) if windows else (
        (name, root / "motion/linux" / theme / name)
        for name in ("x11-1", "x11-2", "wayland-1", "wayland-2"))
    output = {}
    for name, folder in configs:
        meta = json.loads((folder / "timeline.json").read_text())
        scale = meta["scale"]
        assert meta["appearance"] == theme
        states = json.loads((folder / "observations.json").read_text())["states"]
        assert [row["state"] for row in states] == list(profiles)
        output[name] = {}
        for row in states:
            phase = row["state"]
            if windows:
                buttons = {c["name"]: c["rect"] for c in row["automation"]["controls"]
                           if c["role"] == "Button"}
                x, top, w, h = buttons["Next"]
                assert row["dpi"] == 96 and scale == 1
                cx, cy = x+w/2, top+h/2
                if "Previous" in buttons:
                    px, py, pw, ph = buttons["Previous"]
                    previous = px+pw/2
                    assert cy == py+ph/2
                else:
                    # The first Windows recording located only Next. That example
                    # used two 32 pt actions with an 8 pt gap.
                    assert w == h == 32
                    previous = cx - 40
            else:
                x, top, w, h = meta["button_rect_pt"]
                px, py, pw, ph = meta["previous_rect_pt"]
                cx, cy, previous = x+w/2, top+h/2, px+pw/2
                assert cy == py+ph/2
            assert previous < cx
            with Image.open(folder / (phase + ".png")) as image:
                assert list(image.size) == meta["size"]
                candidate = profile(image, previous, cx, cy, scale, theme)
            result = compare(profiles[phase], candidate)
            assert result["max_edge_error_pt"] <= 1, (name, theme, phase, result)
            output[name][phase] = result
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?", default=ARCHIVE)
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--platform", choices=("mac", "linux", "windows"), default="mac")
    args = parser.parse_args()
    report = {}
    for theme in ("light", "dark"):
        if args.platform != "mac":
            report[theme] = compare_resting_frames(args.directory, theme, args.platform == "windows")
            continue
        before_native, _ = captures(BASELINE, theme, "swiftui", baseline=True)
        before, old_crops = captures(BASELINE, theme, "gpui", baseline=True)
        native, native_crops = captures(args.directory / "mac", theme, "swiftui")
        current, new_crops = captures(args.directory / "mac", theme, "gpui")
        report[theme] = {}
        for phase in PHASES:
            old = compare(before_native[phase], before[phase])
            new = compare(native[phase], current[phase])
            assert new["max_edge_error_pt"] <= 1.0, (theme, phase, new)
            assert new["mean_edge_error_pt"] < old["mean_edge_error_pt"], (theme, phase)
            report[theme][phase] = {"before": old, "current": new}
        for phase in ("rest", "pressed"):
            # Left to right, each panel has the same 88 × 46 pt field of view.
            sheet = np.concatenate([np.asarray(group[phase]) for group in
                                    (native_crops, old_crops, new_crops)], axis=1)
            path = args.directory / "mac" / theme / (phase + "-comparison.png")
            if args.check_recorded:
                with Image.open(path) as recorded:
                    assert np.array_equal(recorded, sheet), path
            else:
                Image.fromarray(sheet).save(path)
    path = args.directory / ("results.json" if args.platform == "mac" else args.platform + "-contour.json")
    if args.check_recorded:
        assert json.loads(path.read_text()) == report, path
    else:
        path.write_text(json.dumps(report, indent=2) + "\n")
    print("Verified both toolbar edges in light and dark appearances on", args.platform)


if __name__ == "__main__":
    main()
