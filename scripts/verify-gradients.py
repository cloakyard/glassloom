#!/usr/bin/env python3
"""Compare whole color and gradient tiles after normalizing embedded profiles."""
import argparse
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms

REFERENCE = Path(__file__).resolve().parents[1]/"evidence/interaction/gradients"
STATES = ("standard", "shifted", "translucent", "restored")
GRADIENTS = ("horizontal", "radial", "angular", "diagonal", "ring", "partial")
COLORS = ("blue", "adaptive", "coral")


def read(path, scale, metal=False):
    with Image.open(path) as im:
        assert im.width == 560*scale and im.height in (360*scale, (360+int(metal))*scale), path
        rgb = im.convert("RGB")
        if "icc_profile" in im.info:
            profile = ImageCms.getOpenProfile(io.BytesIO(im.info["icc_profile"]))
            rgb = ImageCms.profileToProfile(rgb, profile, ImageCms.createProfile("sRGB"))
        image = np.array(rgb, dtype=np.int16)[:360*scale]
    # Preserve sharp edges on the reference grid. Do not smooth the angular seam.
    return image if scale == 2 else image.repeat(2, axis=0).repeat(2, axis=1)


def inspect(folder, scale, theme, metal=False):
    images = {}
    bg = [25, 35, 54] if theme == "dark" else [238, 241, 248]
    for state in STATES:
        image = read(folder/(state+".png"), scale, metal)
        assert abs(image[80:652, 20]-bg).max() <= 3, (folder, state, "background")
        images[state] = image
    restored = int(abs(images["standard"]-images["restored"])[64:680].max())
    assert restored <= (5 if folder.name == "swiftui" else 0), (folder, restored)
    return images


def tiles(image):
    for i, key in enumerate(GRADIENTS + COLORS):
        x, y = (24, 200, 376)[i % 3], (40, 168, 296)[i//3]
        height = 32 if key in COLORS else 112
        yield key, image[2*y:2*(y+height), 2*x:2*(x+160)]


def compare(native, trial, scale):
    states = {}
    for state in STATES:
        result = {}
        for key, tile in tiles(abs(native[state]-trial[state])):
            mae = float(tile.mean())
            peak = int(tile.max())
            p99 = int(np.percentile(tile, 99, method="higher"))
            if key in COLORS:
                limit = 8 if key == "adaptive" else 3
                assert mae <= limit and peak <= 24, (state, key, mae, peak)
            else:
                translucent = state == "translucent"
                assert mae <= (4 if translucent else 2), (state, key, mae)
                assert p99 <= (30 if translucent else 18), (state, key, p99)
                # A 1x pixel can straddle opposite sides of a native 2x seam.
                if scale == 1 and key in ("angular", "partial"):
                    assert (tile.max(axis=2) > 60).mean() < 0.002, (state, key)
                else:
                    assert peak <= (42 if scale == 1 else 32), (state, key, peak)
            result[key] = dict(mae=round(mae, 3), p99=p99, peak=peak)
        states[state] = result

    def worst(names, keys):
        return max(states[s][k]["mae"] for s in names for k in keys)
    return dict(states=states, score=dict(opaque=worst(("standard", "shifted"), GRADIENTS),
                translucent=worst(("translucent",), GRADIENTS), swatches=worst(STATES, COLORS),
                restored=np.array_equal(trial["standard"][64:680], trial["restored"][64:680])))


def mac(root, theme):
    folder = root/theme
    conditions = json.loads((folder/"swiftui/conditions.json").read_text())
    assert conditions["scale"] == 2 and conditions["keyWindow"]
    assert conditions["appearance"] == ("NSAppearanceNameDarkAqua" if theme == "dark" else "NSAppearanceNameAqua")
    assert not any(conditions[k] for k in ("increaseContrast", "reduceTransparency", "reduceMotion"))
    windows = json.loads((folder/"gpui/conditions.json").read_text())
    for state in STATES:
        window = windows[state+".png"]
        assert window["applicationActive"] and window["mainWindow"]
        assert all(window[k] == v for k, v in conditions.items())
    native = inspect(folder/"swiftui", 2, theme)
    gpui = inspect(folder/"gpui", 2, theme, True)
    return dict(os=conditions["os"], **compare(native, gpui, 2))


def linux(root, theme, reference=REFERENCE):
    native = inspect(reference/theme/"swiftui", 2, theme)
    report = {}
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            folder = root/f"{backend}-{scale}"
            run = inspect(folder, scale, theme)
            device = next(line.split("=", 1)[1].strip() for line in (folder/"vulkan.txt").read_text().splitlines()
                          if "deviceName" in line)
            report[folder.name] = dict(adapter=device, **compare(native, run, scale))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--linux", choices=("light", "dark"))
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    report = linux(args.root, args.linux) if args.linux else {t: mac(args.root, t) for t in ("light", "dark")}
    path = args.root/"results.json"
    if args.check_recorded:
        assert report == json.loads(path.read_text()), path
    else:
        path.write_text(json.dumps(report, indent=2)+"\n")
    for label, row in report.items():
        print("Gradient error", label, row["score"])
