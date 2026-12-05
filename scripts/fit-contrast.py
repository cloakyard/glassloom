"""Fit a material color transform on the chart and measure it on independent scenes."""
import argparse
import json
from pathlib import Path

import numpy as np

from fixture import capsule_masks, center_y, read_rgb


def fit(directory, theme):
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
    _, masks = capsule_masks(bare, center_y(bare, image("glass")))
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
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, help="increased-contrast capture or published fixture directory")
    root = parser.parse_args().capture
    print(json.dumps({theme: fit(root / theme, theme) for theme in ("light", "dark")}, indent=2))
