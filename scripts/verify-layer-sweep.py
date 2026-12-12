#!/usr/bin/env python3
"""Grade paired 2× SwiftUI and Metal windows and export an sRGB Layers reference."""
import argparse
import csv
from io import BytesIO
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image, ImageCms

layers = runpy.run_path(str(Path(__file__).with_name("verify-calibration-layers.py")))
ART = layers["ART"]
SCENES = layers["SCENES"]
STEPS = layers["STEPS"]
VIEWS = ("bare", *layers["VIEWS"])


def poses():
    for step in STEPS:
        shift = min(step, 128 - step)
        yield step, shift, layers["GAPS"][shift // 16]


def plan():
    rows = list(csv.DictReader((ART / "layer-sweep.csv").read_text().splitlines()))
    expected = [(f"{scene}-{step:03}-{view}", shift, gap)
                for scene in SCENES for step, shift, gap in poses() for view in VIEWS]
    if [(r["name"], int(r["offset_pt"]), int(r["gap_pt"])) for r in rows] != expected:
        raise ValueError("Cases differ from the Layers workbench")
    return [name for name, _, _ in expected]


def conditions(native, metal, theme, names):
    if (not native["key"] or native["scale"] != 2 or native["dark"] != (theme == "dark")
            or any(native[k] for k in ("increaseContrast", "reduceMotion", "reduceTransparency"))):
        raise ValueError("Expected a key 2× SwiftUI window with standard appearance settings")
    if set(metal) != {name + ".png" for name in names}:
        raise ValueError("Incomplete Metal capture receipts")
    appearance = "NSAppearanceNameDarkAqua" if theme == "dark" else "NSAppearanceNameAqua"
    for name, info in metal.items():
        if (not info["keyWindow"] or not info["applicationActive"] or info["appearance"] != appearance
                or any(info[key] != native[key] for key in
                       ("os", "scale", "increaseContrast", "reduceMotion", "reduceTransparency"))):
            raise ValueError(f"Unmatched Metal conditions at {name}")


def artwork(scene, theme):
    name = f"page-{theme}" if scene == "text" else scene
    return layers["rgb"](ART / f"{name}.png")


def bottom_band(tiles):
    # The right group's lower arc ends at y=144. The next 12 pixels sit
    # outside both circles. Use only the right pair to exclude the other layer.
    delta = tiles[2, 144:156, 160:384].astype(float) - tiles[0, 144:156, 160:384]
    return dict(mae=layers["mae"](delta), mean=round(float(delta.mean()), 3),
                peak=int(np.abs(delta).max()))


def shadow_error(live, native, gap):
    """Compare changes from the bare control on the outward lower arcs at 2×."""
    y, x = np.ogrid[:168, :400]
    dx, dy = abs(x + .5 - 272) - (44 + gap), y + .5 - 100
    radius = np.hypot(dx, dy)
    # Exclude the bridge, the inner face and the first point of edge coverage.
    mask = (dx > 0) & (dy > 0) & (radius >= 46) & (radius < 64)
    def delta(tiles):
        return tiles[2][mask].astype(float) - tiles[0][mask]
    return layers["mae"](delta(live) - delta(native))


def grade(native, metal, paper, shift, gap):
    for tiles in (native, metal):
        layers["check_position"](tiles[1:], paper, shift, gap, bare=tiles[0])
    background = layers["mae"](native[0].astype(float) - metal[0])
    if background > .5:
        raise ValueError("Unmatched bare controls")
    return dict(offset_pt=shift, gap_pt=gap, bare_mae=background,
                swiftui_below=bottom_band(native), metal_below=bottom_band(metal),
                metal_shadow_mae=shadow_error(metal, native, gap),
                **layers["scores"](metal[1:], native[1:], gap))


def verify_theme(directory, theme, names, comparisons=None):
    native, metal = (directory / theme / app for app in ("swiftui", "gpui"))
    conditions(*(json.loads((d / "conditions.json").read_text()) for d in (native, metal)),
               theme, names)
    profile = transform = None

    def load(path):
        nonlocal profile, transform
        with Image.open(path) as image:
            if image.width != 640 or image.height < 484:
                raise ValueError(f"Unexpected window dimensions in {path}")
            if profile is None:
                profile = image.info["icc_profile"]
                transform = ImageCms.buildTransformFromOpenProfiles(
                    ImageCms.ImageCmsProfile(BytesIO(profile)), ImageCms.createProfile("sRGB"), "RGB", "RGB")
            if image.info.get("icc_profile") != profile:
                raise ValueError(f"Display profile changed in {path}")
            tile = image.crop((120, 316, 520, 484)).convert("RGB")
            return np.asarray(ImageCms.applyTransform(tile, transform))

    results, pairs = {}, []
    for scene in SCENES:
        paper = artwork(scene, theme)
        results[scene] = {}
        forward = {}
        for step, shift, gap in poses():
            key = f"{scene}-{step:03}"
            a, b = (np.stack([load(folder / f"{key}-{view}.png") for view in VIEWS])
                    for folder in (native, metal))
            try:
                row = grade(a, b, paper, shift, gap)
                if comparisons is not None:
                    row["linux"] = {}
                    for label, samples in comparisons[scene].items():
                        views = samples[step // 16]
                        layers["check_position"](views, paper, shift, gap, shadow=label == "shadow")
                        tiles = np.stack([layers["backdrop"](paper, shift), *views])
                        row["linux"][label] = dict(shadow_mae=shadow_error(tiles, a, gap),
                                                   below=bottom_band(tiles),
                                                   **layers["scores"](views, a[1:], gap))
            except ValueError as error:
                raise ValueError(f"{theme} {key}: {error}") from error
            if step <= 64:
                forward[shift] = (a, b)
            else:
                row["return_mae"] = {app: layers["mae"](first.astype(float) - repeat)
                                     for app, first, repeat in zip(("swiftui", "metal"),
                                                                  forward[shift], (a, b), strict=True)}
            results[scene][str(step)] = row
            pairs.append(np.concatenate(a[3:], axis=1))
    return results, np.concatenate(pairs)


def verify(directory):
    names = plan()
    reports, atlases = {}, {}
    for theme in ("light", "dark"):
        reports[theme], atlases[theme] = verify_theme(directory, theme, names)
    # Export only once both appearances and both paint orders have passed.
    for theme, atlas in atlases.items():
        path = directory / f"layer-sweep-{theme}-srgb.webp"
        Image.fromarray(atlas).save(path, lossless=True)
        if not np.array_equal(layers["rgb"](path), atlas):
            raise ValueError(f"Lossless reference round trip failed in {path}")
    (directory / "layer-sweep.json").write_text(json.dumps(reports, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    verify(args.directory)
    print("Checked 720 native captures and exported the two Layers atlases")
