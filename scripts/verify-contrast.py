"""Compare glass in the contrast setting actually reported by macOS and SwiftUI."""
import argparse
import json
from pathlib import Path

import numpy as np
from fixture import STRENGTHS, capsule_masks, center_y, preset_sheet, read_rgb
from verify import check, comparison


def conditions(directory, theme, contrast):
    records = json.loads((directory / "conditions.json").read_text())
    assert records.keys() == {p.name for p in directory.glob("*.png")}, "missing image or conditions"
    assert all(f"strength-{p:03}.png" in records for p in STRENGTHS)
    for specimen in ("appkit", "swiftui-clear", "swiftui-regular"):
        assert f"{specimen}.png" in records and f"{specimen}-shifted.png" in records
    assert {"ramp-backdrop.png", "ramp-swiftui-regular.png", "ramp-swiftui-frosted.png"} <= records.keys()
    common = records["backdrop.png"]
    native_name = "DarkAqua" if theme == "dark" else "Aqua"
    assert common["appearance"] in ("NSAppearanceName" + native_name, "NSAppearanceNameAccessibility" + native_name)
    assert common["gpuiColorScheme"] == theme, (theme, common)
    assert common["keyWindow"] and common["mainWindow"] and common["applicationActive"]
    assert common["increaseContrast"] == (contrast == "increased"), common
    for filename, recorded in records.items():
        expected = dict(common)
        if "swiftui-" in filename:
            expected["swiftuiContrast"] = contrast
        assert recorded == expected, (filename, recorded, expected)
    return common, len(records)


def inspect(directory, theme, contrast, baseline, calibrated=False):
    common, count = conditions(directory, theme, contrast)
    calibrated = calibrated and not common["reduceTransparency"]
    bare = read_rgb(directory, "backdrop")
    cy = center_y(bare, read_rgb(directory, "glass"))
    assert bare.shape[1] / 700 == common["scale"]
    capsule, masks = capsule_masks(bare, cy)

    def scores(a, b):
        assert a.shape == b.shape == bare.shape
        delta = np.abs(a - b)
        return {k: round(float(delta[mask].mean()), 3) for k, mask in masks.items()}

    if baseline:
        previous, _ = conditions(baseline, theme, "standard")
        for field in ("os", "scale", "reduceMotion", "reduceTransparency", "gpuiColorScheme"):
            assert common[field] == previous[field], f"unmatched {field} in reference run"
        assert cy == center_y(read_rgb(baseline, "backdrop"), read_rgb(baseline, "glass"))

    chart_presets = {"clear": "glass", "regular": "gpui-regular", "frosted": "strength-100"}
    rows = []
    for scene in ("chart", "steps"):
        prefix = "steps-" if scene == "steps" else ""
        backdrop = read_rgb(directory, prefix + "backdrop")
        if baseline:
            assert scores(backdrop, read_rgb(baseline, prefix + "backdrop"))["interior"] < .5, "backdrop differs"
        for style in ("clear", "regular", "frosted"):
            gpui = "steps-gpui-" + style if prefix else chart_presets[style]
            swiftui = prefix + "swiftui-" + style
            actual, reference = read_rgb(directory, gpui), read_rgb(directory, swiftui)
            for frame in (actual, reference):
                assert scores(frame, backdrop)["interior"] > 2, (scene, style, "missing material")
            row = {"scene": scene, "style": style, "gpui_vs_swiftui": scores(actual, reference)}
            if calibrated and common["os"] == "Version 27.2.1 (Build 26B131)":
                assert row["gpui_vs_swiftui"]["interior"] < 10 and row["gpui_vs_swiftui"]["rim"] < 19, row
            if baseline:
                row["swiftui_change_from_standard"] = scores(reference, read_rgb(baseline, swiftui))
                standard_gpui = read_rgb(baseline, gpui)
                row["gpui_change_from_standard"] = scores(actual, standard_gpui)
                row["gpui_peak_capsule_change"] = int(np.abs(actual - standard_gpui)[capsule].max())
            rows.append(row)
    result = {"conditions": common, "swiftui_contrast": contrast, "frames": count, "comparisons": rows}
    if calibrated:
        scale = common["scale"]
        y, x = np.indices(bare.shape[:2])
        label = (abs(y - cy) < 12 * scale) & (abs(x - bare.shape[1] / 2) < 53 * scale)
        foreground = 255 if theme == "dark" else 0
        # Identify solid text pixels independently of the high-contrast material.
        reference = read_rgb(baseline or directory, "gpui-regular")
        ink = label & (np.abs(reference - foreground).max(axis=2) <= 1) & (np.abs(bare - foreground).max(axis=2) > 40)
        assert ink.sum() > 100
        previous = None
        adjacent = []
        for level in STRENGTHS:
            frame = read_rgb(directory, f"strength-{level:03}")
            assert (np.abs(frame[ink] - foreground).max(axis=1) <= 4).mean() > .98, (theme, level, "foreground")
            material = frame[masks["interior"]]
            if previous is not None:
                adjacent.append(round(float(np.abs(material - previous).mean()), 3))
            previous = material
        # At increased contrast, Clear is dark and Aqua Regular is nearly white.
        assert min(adjacent) > .05 and max(adjacent) < 20, (theme, adjacent)
        result["adjacent_strength_mae"] = adjacent
        result["solid_foreground_pixels_checked"] = int(ink.sum())
    return result


def verify_transition(transition, increased, standard):
    records = json.loads((transition / "conditions.json").read_text())
    assert records.keys() == {"standard.png", "increased.png"}
    theme = records["standard.png"]["gpuiColorScheme"]
    assert theme in ("light", "dark")
    peaks = {}
    for state, root in (("standard", standard), ("increased", increased)):
        directory = root / theme
        fresh = json.loads((directory / "conditions.json").read_text())
        assert records[state + ".png"] == fresh["gpui-regular.png"], (theme, state)
        bare = read_rgb(directory, "backdrop")
        capsule, _ = capsule_masks(bare, center_y(bare, read_rgb(directory, "glass")))
        expected = read_rgb(directory, "gpui-regular")
        delta = np.abs(read_rgb(transition, state) - expected)[capsule]
        peaks[state] = int(delta.max())
        assert delta.mean() < .5, (theme, state, peaks)
    return theme, peaks


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("contrast", choices=["standard", "increased"])
    parser.add_argument("--standard-run", type=Path, help="matched raw standard-contrast capture on the same Mac")
    parser.add_argument("--require-calibrated", action="store_true", help="check increased-contrast material, rim, text and all strengths")
    parser.add_argument("--transition", type=Path, action="append", default=[], help="idle window transition to compare with both reference runs")
    args = parser.parse_args()
    if args.require_calibrated and args.contrast != "increased":
        parser.error("--require-calibrated expects increased contrast")
    if args.transition and (args.standard_run is None or args.contrast != "increased"):
        parser.error("--transition requires increased contrast and --standard-run")
    output = args.directory / "verified"
    output.mkdir(exist_ok=True)
    report = {}
    for theme in ("light", "dark"):
        source = args.directory / theme
        baseline = args.standard_run / theme if args.standard_run else None
        report[theme] = inspect(source, theme, args.contrast, baseline, args.require_calibrated)
        if args.contrast == "standard" and not report[theme]["conditions"]["reduceTransparency"]:
            check(source, require_strength=True)
        comparison(source, output / f"{theme}.png")
        if baseline:
            columns = []
            for directory, label in ((baseline, "Standard"), (source, args.contrast.capitalize())):
                for engine in ("SwiftUI", "GPUI"):
                    paths = [directory / f"steps-{engine.lower()}-{preset}.png" for preset in ("clear", "regular", "frosted")]
                    columns.append((f"{engine} · {label}", paths))
            cy = center_y(read_rgb(source, "backdrop"), read_rgb(source, "glass"))
            preset_sheet(columns, cy, output / f"{theme}-contrast.png")
        print(f"{theme}: {report[theme]['frames']} frames, SwiftUI and macOS both reported {args.contrast} contrast")
    for transition in args.transition:
        theme, peaks = verify_transition(transition, args.directory, args.standard_run)
        report[theme].setdefault("idle_transitions", []).append({"peak_channel_error_against_fresh_window": peaks})
    (output / "results.json").write_text(json.dumps(report, indent=2) + "\n")
