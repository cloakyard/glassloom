"""Fit a material color transform on the chart and measure it on independent scenes."""
import argparse
import json
from pathlib import Path

import numpy as np

from fixture import capsule_masks, center_y, read_rgb


def fit_rim(bare, gpui, native, center, slope, offset):
    from scipy.optimize import least_squares

    height, width = bare.shape[:2]
    scale = width / 700
    y, x = np.indices((height, width)) + .5
    dx, dy = (x - width / 2) / scale, (y - center) / scale
    radial = np.hypot(np.maximum(abs(dx) - 86, 0), dy)
    depth = 38 - radial
    band = (depth > 0) & (depth <= 3)
    facing = (abs(dy[band] / radial[band]) ** 2.4)[:, None]
    depth = depth[band, None]
    coverage = np.clip(.5 + scale * depth, 0, 1)
    backdrop = bare[band]
    # Undo coverage before fitting. Coverage is applied after the material pass in Metal.
    material = np.clip(slope * ((gpui[band] - backdrop * (1 - coverage)) / coverage) + offset, 0, 255)
    target = native[band]

    def residual(params):
        amplitude, decay, inset = params
        highlight = amplitude * facing * np.exp(-depth / decay)
        color = material + (255 - material) * highlight
        alpha = np.clip(.5 + scale * (depth - inset), 0, 1)
        return (alpha * color + (1 - alpha) * backdrop - target).ravel()

    fit = least_squares(residual, [.11, .65, .20], bounds=([0, .15, 0], [1, 3, 1]), loss="soft_l1", f_scale=5)
    return dict(zip(("highlight", "decay_pt", "inset_pt"), fit.x.round(5)))


def fit(directory, theme, focus=None):
    records = json.loads((directory / "conditions.json").read_text())
    common = records["backdrop.png"]
    assert common["increaseContrast"] and not common["reduceTransparency"]
    assert common["gpuiColorScheme"] == theme and common["scale"] == 2
    assert common["keyWindow"] and common["mainWindow"] and common["applicationActive"]

    def image(name):
        expected = dict(common)
        if "swiftui-" in name:
            expected["swiftuiContrast"] = "increased"
        assert records[name + ".png"] == expected, name
        return read_rgb(directory, name)

    bare = image("backdrop")
    center = center_y(bare, image("glass"))
    _, masks = capsule_masks(bare, center)
    interior = masks["interior"]
    results = {}
    for style, chart in (("clear", "glass"), ("regular", "gpui-regular"), ("frosted", "strength-100")):
        # Fit one slope and offset across all three recorded RGB channels, excluding ink and rim.
        x = image(chart)[interior].ravel().astype(np.float64)
        y = image("swiftui-" + style)[interior].ravel()
        slope, offset = np.linalg.lstsq(np.column_stack((x, np.ones_like(x))), y, rcond=None)[0]
        validation = [("steps", "steps-gpui-" + style, "steps-swiftui-" + style)]
        if style in ("clear", "regular"):
            shifted = "shifted" if style == "clear" else "gpui-regular-shifted"
            validation.append(("shifted", shifted, "swiftui-" + style + "-shifted"))
        scores = {}
        for scene, specimen, reference in validation:
            actual, native = image(specimen), image(reference)
            assert actual.shape == native.shape == bare.shape
            prediction = np.rint(np.clip(slope * actual + offset, 0, 255))
            scores[scene] = {
                region: {"measured": round(float(np.abs(actual[mask] - native[mask]).mean()), 3),
                         "predicted": round(float(np.abs(prediction[mask] - native[mask]).mean()), 3)}
                for region, mask in masks.items()
            }
        results[style] = {"slope": round(float(slope), 8), "offset_rgb_255": round(float(offset), 8),
                          "validation": scores}
        if focus:
            results[style]["active_rim"] = fit_rim(bare, image(chart), image("swiftui-" + style), center, slope, offset)
            # The focus fixture holds the same geometry and swaps only the active window.
            focus_records = json.loads((focus / "conditions.json").read_text())
            pair = []
            for engine in ("gpui", "swiftui"):
                name = f"chart-{engine}-{style}-inactive"
                expected = {**common, "keyWindow": False, "mainWindow": False}
                if engine == "swiftui":
                    expected["swiftuiContrast"] = "increased"
                assert focus_records[name + ".png"] == expected
                pair.append(read_rgb(focus, name)[interior].ravel().astype(float))
            x, y = pair
            fitted = np.linalg.lstsq(np.column_stack((x, np.ones_like(x))), y, rcond=None)[0]
            results[style]["inactive_fit"] = {"slope": round(float(fitted[0]), 6), "offset_rgb_255": round(float(fitted[1]), 6)}
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, help="increased-contrast capture or published fixture directory")
    parser.add_argument("--focus", type=Path, help="pre-correction inactive captures for the full renderer fit (requires SciPy)")
    args = parser.parse_args()
    print(json.dumps({theme: fit(args.capture / theme, theme, args.focus / theme if args.focus else None)
                      for theme in ("light", "dark")}, indent=2))
