#!/usr/bin/env python3
"""Compare foreground 96 DPI Windows drawing captures with the native 2× SwiftUI pixel grids."""
import argparse
import json
from pathlib import Path
import runpy

from PIL import Image, ImageChops

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent / "evidence/interaction"


def check_window(study, folder, states, size, *, require_access=False):
    observations = json.loads((folder / "observations.json").read_text())["states"]
    expected = list(states)
    # Old archives contain neither the Tab frame nor automation records.
    # Never treat an incomplete new capture as a legacy one.
    # Interactive component studies also use this window check. Their UIA
    # reports describe actionable children and follow their own key sequence.
    drawing = study in {"images", "shapes", "gradients"}
    access = require_access or (drawing and any(
        "automation" in r or r["state"] == "tab" for r in observations
    ))
    if access:
        expected.insert(1, "tab")
    assert [r["state"] for r in observations] == expected, folder
    assert len({r["window"] for r in observations}) == 1
    for row in observations:
        assert row["windows"] == 1 and row["title"] == "Glass " + study and row["dpi"] == 96, row
        assert row["size"] == size and row["translation_px"] == [0, 0], row
        if access:
            tree = row.get("automation")
            assert tree and tree["controls"] == [], (row["state"], tree)
            root = tree["root"]
            assert root["role"] == "Window" and root["name"] == row["title"] and root["enabled"], row
            assert tree["focused"] == root, row
            assert root["invoke"] is False and root["expandCollapse"] is False, row
            assert not {"range", "value", "toggle", "selected"}.intersection(root), row
    if access:
        with Image.open(folder / (expected[0] + ".png")) as first, Image.open(folder / "tab.png") as tab:
            assert first.size == tab.size == tuple(size), folder
            assert ImageChops.difference(first.convert("RGB"), tab.convert("RGB")).getbbox() is None, folder
        return dict(states=len(observations), window_focus=True, tab_pixels_unchanged=True,
                    child_controls=0)


def verify(study, folder, theme, *, fresh=False):
    suite = runpy.run_path(str(SCRIPTS / f"verify-{study}.py"))
    reference = ROOT / study / theme / "swiftui"
    native = json.loads((reference / "conditions.json").read_text())
    assert native["scale"] == 2 and native["keyWindow"]
    assert native["appearance"] == ("NSAppearanceNameDarkAqua" if theme == "dark" else "NSAppearanceNameAqua")
    assert not any(native[k] for k in ("increaseContrast", "reduceMotion", "reduceTransparency"))
    states = suite["STATES"]
    shape = study == "shapes"
    if shape:
        states = (*states[:3], "curves", "circular", *suite["SHIFTS"], "restored")
    size = [520, 352] if shape else [560, 360]
    access = check_window(study, folder, states, size, require_access=fresh)
    if shape:
        hits = [line.removeprefix("shape hit ") for line in (folder / "app.log").read_text().splitlines()
                if line.startswith("shape hit ")]
        differences = {}
        comparison = suite["grade_frames"](reference, folder, 1, theme, False, hits, differences=differences)
        if fresh:
            suite["check_regular_rim"](comparison["states"]["wide"]["glass_capsule"], theme, 1)
        # Preserve the ordinary SwiftUI thresholds in the report. Only the two
        # measured WARP differences are open, and each has a regression bound.
        known = {"border/ellipse"} if theme == "light" else {"border/ellipse", "compact_gray/rim"}
        assert differences.keys() <= known, differences
        if "border/ellipse" in differences:
            assert differences["border/ellipse"]["measured"] >= (.8845 if theme == "light" else .8803), differences
        if "compact_gray/rim" in differences:
            assert differences["compact_gray/rim"]["measured"] <= 5.045, differences
        comparison["open_differences"] = differences
        clipped = folder / "clipped"
        check_window(study, clipped, [f"step-{i}" for i in range(6)], size)
        motion = runpy.run_path(str(SCRIPTS / "verify-shape-motion.py"))
        _, anchors = motion["grade"](ROOT / study / "motion/mac" / theme / "swiftui", theme, "swiftui")
        comparison["clipped"] = motion["grade_clips"](clipped, folder, 1, anchors, motion["still_reader"]())
    else:
        inspect = suite["inspect"]
        comparison = suite["compare"](inspect(reference, 2, theme), inspect(folder, 1, theme), 1)
    if access:
        comparison["automation"] = access
    return dict(swiftui_os=native["os"], windows_dpi=96, **comparison)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("theme", choices=("light", "dark"))
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--require-targets", action="store_true", help="fail on any outstanding SwiftUI target")
    args = parser.parse_args()
    for study in ("images", "gradients", "shapes"):
        folder = args.capture / f"{study}-{args.theme}" if args.capture else ROOT / study / "windows" / args.theme
        report = verify(study, folder, args.theme, fresh=args.capture is not None)
        if args.require_targets:
            assert not report.get("open_differences"), report["open_differences"]
        path = folder / "results.json"
        if args.check_recorded:
            assert json.loads(path.read_text()) == report, path
        else:
            path.write_text(json.dumps(report, indent=2) + "\n")
        print(study, args.theme, len(report["states"]), "states", report.get("score", report.get("worst_tile_mae")))
