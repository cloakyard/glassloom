"""Regrade offscreen HLSL against the recorded SwiftUI tonal steps."""
from pathlib import Path
import argparse
import json

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def measure(directory, mode, warp=False):
    crop = [428, 269, 972, 461]
    if not warp:
        conditions = json.loads((directory / "conditions.json").read_text())
        assert conditions["shader"] == "HLSL" and conditions["device"] and conditions["backend"]
        assert conditions["dark"] == (mode == "dark") and not conditions["increased_contrast"]
        assert conditions["scale"] == 2 and conditions["center"] == [272, 96]
        assert conditions["crop"] == crop
    reference = ROOT / "evidence/macos" / ("dark" if mode == "dark" else "")
    y, x = np.indices((192, 544)) + .5
    dx, dy = (x-272)/2, (y-96)/2
    distance = np.hypot(np.maximum(abs(dx)-86, 0), dy)-38
    inside = (distance < -2) & ((abs(dx) > 53) | (abs(dy) > 12))
    rim = (distance <= 0) & (distance >= -2)
    result = {}
    for style in ("clear", "regular", "frosted"):
        source = reference / ("strength" if style == "frosted" else "") / f"steps-swiftui-{style}.png"
        with Image.open(source) as image:
            expected = np.asarray(image.convert("RGB").crop(crop))
        if not warp:
            with Image.open(directory / f"{style}-swiftui.png") as image:
                assert np.array_equal(expected, np.asarray(image)), "reference crop changed"
        with Image.open(directory / f"{style}-hlsl.png") as image:
            actual = np.asarray(image.convert("RGB"))
        assert actual.shape == expected.shape == (192, 544, 3)
        diff = np.abs(actual.astype(float) - expected)
        result[style] = dict(interior=round(float(diff[inside].mean()), 2),
                             rim=round(float(diff[rim].mean()), 2))
        assert diff[inside].mean() < 8, f"{mode} {style} interior error {result[style]['interior']} exceeds the material limit"
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--warp", action="store_true", help="grade the native D3D11 test output against the original SwiftUI images")
    args = parser.parse_args()
    results = {mode: measure(args.directory / mode, mode, args.warp) for mode in ("light", "dark")}
    path = args.directory / "summary.json"
    if args.check_recorded:
        assert results == json.loads(path.read_text())
    else:
        path.write_text(json.dumps(results, indent=2)+"\n")
    print("Offscreen HLSL vs SwiftUI, mean absolute error per RGB channel out of 255", results)
