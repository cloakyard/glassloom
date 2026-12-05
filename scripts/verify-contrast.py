"""Compare glass in the contrast setting actually reported by macOS and SwiftUI."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from fixture import STRENGTHS, center_y
from verify import check, comparison


def read(directory, name):
    with Image.open(directory / f"{name}.png") as image:
        return np.asarray(image.convert("RGB"), dtype=np.int16)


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


def inspect(directory, theme, contrast, baseline):
    common, count = conditions(directory, theme, contrast)
    bare = read(directory, "backdrop")
    cy = center_y(bare, read(directory, "glass"))
    height, width = bare.shape[:2]
    scale = width / 700
    assert scale == common["scale"]
    y, x = np.indices((height, width)) + .5
    dx, dy = (x - width / 2) / scale, (y - cy) / scale
    distance = np.hypot(np.maximum(abs(dx) - 86, 0), dy) - 38
    masks = {"interior": (distance < -2) & ((abs(dx) > 53) | (abs(dy) > 12)),
             "rim": (distance <= 0) & (distance >= -2)}

    def scores(a, b):
        assert a.shape == b.shape == bare.shape
        delta = np.abs(a - b)
        return {k: round(float(delta[mask].mean()), 3) for k, mask in masks.items()}

    if baseline:
        previous, _ = conditions(baseline, theme, "standard")
        for field in ("os", "scale", "reduceMotion", "reduceTransparency", "gpuiColorScheme"):
            assert common[field] == previous[field], f"unmatched {field} in reference run"
        assert cy == center_y(read(baseline, "backdrop"), read(baseline, "glass"))

    chart_presets = {"clear": "glass", "regular": "gpui-regular", "frosted": "strength-100"}
    rows = []
    for scene in ("chart", "steps"):
        prefix = "steps-" if scene == "steps" else ""
        backdrop = read(directory, prefix + "backdrop")
        if baseline:
            assert scores(backdrop, read(baseline, prefix + "backdrop"))["interior"] < .5, "backdrop differs"
        for style in ("clear", "regular", "frosted"):
            gpui = "steps-gpui-" + style if prefix else chart_presets[style]
            swiftui = prefix + "swiftui-" + style
            actual, reference = read(directory, gpui), read(directory, swiftui)
            for frame in (actual, reference):
                assert scores(frame, backdrop)["interior"] > 2, (scene, style, "missing material")
            row = {"scene": scene, "style": style, "gpui_vs_swiftui": scores(actual, reference)}
            if baseline:
                row["swiftui_change_from_standard"] = scores(reference, read(baseline, swiftui))
                row["gpui_change_from_standard"] = scores(actual, read(baseline, gpui))
            rows.append(row)
    return {"conditions": common, "swiftui_contrast": contrast, "frames": count, "comparisons": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("contrast", choices=["standard", "increased"])
    parser.add_argument("--standard-run", type=Path, help="matched raw standard-contrast capture on the same Mac")
    args = parser.parse_args()
    output = args.directory / "verified"
    output.mkdir(exist_ok=True)
    report = {}
    for theme in ("light", "dark"):
        source = args.directory / theme
        report[theme] = inspect(source, theme, args.contrast, args.standard_run / theme if args.standard_run else None)
        if args.contrast == "standard" and not report[theme]["conditions"]["reduceTransparency"]:
            check(source, require_strength=True)
        comparison(source, output / f"{theme}.png")
        print(f"{theme}: {report[theme]['frames']} frames, SwiftUI and macOS both reported {args.contrast} contrast")
    (output / "results.json").write_text(json.dumps(report, indent=2) + "\n")
