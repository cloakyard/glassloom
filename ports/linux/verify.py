"""Verify real Linux windows against each other and the stored macOS SwiftUI originals."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from fixture import center_y

NATIVE = ROOT / "reference/fixtures/macos"
PRESETS = {
    "clear": "steps-swiftui-clear",
    "regular": "steps-swiftui-regular",
    "frosted": "strength/steps-swiftui-frosted",
}
FRAMES = ["chart-regular", "chart-shifted", "steps-bare", "steps-clear", "steps-25",
          "steps-regular", "steps-49", "steps-75", "steps-frosted", "steps-clipped",
          "steps-marker", "steps-overlap", "steps-second", "resized", "restored",
          "labeled-clear", "labeled-regular", "labeled-frosted"]


def image(path):
    with Image.open(path) as im:
        return im.convert("RGB")


def reference(name, scale, native_dir, *, key=True):
    # Register the native capsule center without assuming a particular titlebar height.
    bare = "steps-backdrop" if "steps" in name else (
        "backdrop-shifted" if "shifted" in name else "backdrop")
    if not key:
        bare = "steps-backdrop-inactive"
    path = native_dir / f"{name}.png"
    if not path.exists() and path.parent.name == "strength":
        path = native_dir / path.name  # compare-native writes the full suite into one directory.
    conditions = json.loads((path.parent / "conditions.json").read_text())[path.name]
    assert conditions["appearance"] in ("NSAppearanceNameAqua", "NSAppearanceNameDarkAqua") and conditions["keyWindow"] == key, conditions
    if not key:
        assert conditions["applicationActive"] and not conditions["mainWindow"], conditions
    assert conditions["scale"] == 2 and not (conditions["reduceTransparency"] or conditions["increaseContrast"]), conditions
    native = image(path)
    cy = center_y(np.asarray(image(native_dir / f"{bare}.png")), np.asarray(native))
    native_scale = native.width / 700
    top = round(cy - 150 * native_scale)
    return native.crop((0, top, native.width, top + round(300 * native_scale))).resize(
        (round(700 * scale), round(300 * scale)), Image.Resampling.BOX)


def vulkan_device(selected, summary, require_hardware):
    # The first enumerated GPU can be a different adapter, especially on
    # hybrid laptops and machines with a software Vulkan ICD installed.
    name = selected.removesuffix(" (Vulkan)").strip('"')
    devices = [dict(re.findall(r"^\s*(\w+)\s*=\s*(.+)$", block, re.M))
               for block in re.split(r"^GPU\d+:\s*$", summary, flags=re.M)[1:]]
    matches = [gpu for gpu in devices if gpu.get("deviceName") == name]
    if len(matches) != 1:
        raise ValueError(f"Expected one Vulkan device named {name}, found {len(matches)}")
    gpu = matches[0]
    if require_hardware and gpu["deviceType"] not in (
            "PHYSICAL_DEVICE_TYPE_DISCRETE_GPU", "PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU"):
        raise ValueError(f"Hardware Vulkan required, got {name} ({gpu['deviceType']})")
    return gpu


def check(directory, scale, native_dir, activation_dir=None, *, require_hardware=False):
    native_appearance = json.loads((native_dir / "conditions.json").read_text())["glass.png"]["appearance"]
    dark = native_appearance == "NSAppearanceNameDarkAqua"
    frames = FRAMES + (["transition-light", "transition-restored"] if dark else [])
    if activation_dir:
        frames += [f"{state}-{style}" for style in PRESETS for state in ("inactive", "reactivated")]
    pixels = {name: np.asarray(image(directory / f"{name}.png")) for name in frames}
    if dark:
        assert np.array_equal(pixels["transition-light"], pixels["transition-restored"]), "light restoration"
        assert not np.array_equal(pixels["chart-regular"], pixels["transition-light"]), "idle theme change"
    for name, frame in pixels.items():
        w, h = (804, 404) if name == "resized" else (700, 364)
        assert frame.shape == (h * scale, w * scale, 3), (directory, name, frame.shape)
    height = round(300 * scale)
    chart = {name: im[:height].astype(np.int16) for name, im in pixels.items()}
    y, x = (np.indices((height, round(700 * scale))) + .5) / scale
    dx, dy = x - 350, y - 150
    distance = np.hypot(np.maximum(abs(dx) - 86, 0), dy) - 38
    material = (distance < -2) & ((abs(dx) > 53) | (abs(dy) > 12))
    rim = (distance <= 0) & (distance >= -2)
    bare, regular = chart["steps-bare"], chart["steps-regular"]

    for name in ("steps-clear", "steps-25", "steps-regular", "steps-75", "steps-frosted"):
        assert np.array_equal(chart[name][distance > 2], bare[distance > 2]), name
    levels = ("clear", "25", "49", "regular", "75", "frosted")
    for prev, nxt in zip(levels, levels[1:]):
        assert not np.array_equal(chart[f"steps-{prev}"][material], chart[f"steps-{nxt}"][material]), (prev, nxt)
    clipped = chart["steps-clipped"]
    # liquid_glass.rs rounds the right scissor edge out to the next pixel.
    # At 125% the last covered column is 437 and column 438 must be bare.
    split = math.ceil(350 * scale)
    assert np.array_equal(clipped[:, :split], regular[:, :split])
    assert np.array_equal(clipped[:, split:], bare[:, split:])
    # Only pixels straddling a fractional quad edge can be antialiased.
    margin = .5 / scale
    marker = (abs(dx) <= 5 - margin) & (abs(dy) <= 50 - margin)
    outside = (abs(dx) >= 5 + margin) | (abs(dy) >= 50 + margin)
    assert (chart["steps-marker"][marker] == [245, 36, 96]).all()
    assert np.array_equal(chart["steps-marker"][outside], regular[outside])
    overlap = chart["steps-overlap"]
    assert np.array_equal(overlap[x < 383], regular[x < 383])
    # In the common interior, lens two reads the already rendered first lens.
    second_distance = np.hypot(np.maximum(abs(x - 454) - 41, 0), y - 157) - 29
    common = (distance < -4) & (second_distance < -4)
    for other in (regular, chart["steps-second"]):
        assert np.abs(overlap[common] - other[common]).mean() > 2
    assert np.array_equal(pixels["restored"], pixels["steps-overlap"])
    assert np.abs(chart["chart-regular"] - chart["chart-shifted"])[material].mean() > 10

    comparisons = {f"labeled-{style}": name for style, name in PRESETS.items()}
    comparisons.update({"chart-regular": "swiftui-regular", "chart-shifted": "swiftui-regular-shifted"})
    scores = {}
    for name, native in comparisons.items():
        delta = abs(chart[name] - np.asarray(reference(native, scale, native_dir)))
        inside, edge = (float(delta[mask].mean()) for mask in (material, rim))
        limits = (9, 36) if name == "labeled-clear" else (8, 20) if name == "labeled-frosted" else (12, 24)
        assert inside < limits[0] and edge < limits[1], (directory, name, inside, edge)
        scores[name] = {"material_mae_255": round(inside, 3), "rim_mae_255": round(edge, 3)}
    if activation_dir:
        for style in PRESETS:
            name = f"inactive-{style}"
            native = f"steps-swiftui-{style}-inactive"
            record = json.loads((activation_dir / "conditions.json").read_text())[native + ".png"]
            assert record["appearance"] == native_appearance, record
            delta = abs(chart[name] - np.asarray(reference(native, scale, activation_dir, key=False)))
            inside, edge = (float(delta[mask].mean()) for mask in (material, rim))
            assert inside < 9 and edge < 21, (directory, name, inside, edge)
            assert np.array_equal(pixels[f"reactivated-{style}"], pixels[f"labeled-{style}"]), name
            assert np.array_equal(chart[name][distance > 2], chart[f"labeled-{style}"][distance > 2]), name
            assert abs(chart[name] - chart[f"labeled-{style}"])[material].mean() > 1, name
            scores[name] = {"material_mae_255": round(inside, 3), "rim_mae_255": round(edge, 3)}
    log = (directory / "window.log").read_text()
    selected = next(line.split("Selected GPU adapter: ")[1] for line in log.splitlines()
                    if "Selected GPU adapter: " in line)
    assert "Vulkan" in selected
    # The original light-only lab recorded activation and scale before the appearance field existed.
    appearance_field = "" if not dark and " dark=" not in log else f" dark={str(dark).lower()}"
    for percent in (0, 25, 49, 50, 75, 100):
        assert f"fixture strength={percent} active=true scale={scale:g} bare=false{appearance_field}" in log
    gpu = vulkan_device(selected, (directory / "vulkan.txt").read_text(), require_hardware)
    result = {"native_appearance": native_appearance, "adapter": selected, "driver": gpu["driverInfo"],
              "device_type": gpu["deviceType"],
              "device_scale": scale, "swiftui": scores,
              "rgb_sha256": {k: hashlib.sha256(v.tobytes()).hexdigest() for k, v in pixels.items()}}
    targets = [line for line in log.splitlines() if line.startswith("glass-target ")]
    if targets:
        result["targets"] = targets
    return result


def sheet(root, output, native_dir):
    result = Image.new("RGB", (898, 334), "#f5f5f2")
    pen = ImageDraw.Draw(result)
    font = ImageFont.load_default()
    rows = ["SwiftUI", "X11", "Wayland"]
    for i, style in enumerate(PRESETS):
        left = 84 + 270 * i
        pen.text((left + 6, 12), style.capitalize(), font=font, fill="#222")
        for j, label in enumerate(rows):
            top = 38 + j * 97
            if i == 0:
                pen.text((12, top + 39), label, font=font, fill="#222")
            img = reference(PRESETS[style], 2, native_dir) if j == 0 else image(
                root / (label.lower() + "-2") / f"labeled-{style}.png")
            specimen = img.crop((434, 210, 966, 390)).resize((266, 90), Image.Resampling.LANCZOS)
            result.paste(specimen, (left, top))
    result.save(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("captures", type=Path)
    parser.add_argument("--save", type=Path, help="write the evidence summary and specimen sheet")
    parser.add_argument("--native", type=Path, default=NATIVE, help="matching Aqua or Dark Aqua capture directory")
    parser.add_argument("--activation-native", type=Path, help="matching --capture-activation light or dark directory")
    parser.add_argument("--scale", type=float, choices=(1, 1.25, 1.5, 1.75, 2), action="append",
                        help="check one X11 and Wayland pair per scale (default 1 and 2)")
    parser.add_argument("--require-hardware", action="store_true",
                        help="require a matching discrete or integrated GPU in vulkaninfo")
    args = parser.parse_args()
    results = {}
    scales = args.scale or (1, 2)
    for scale in scales:
        for backend in ("x11", "wayland"):
            label = f"{backend}-{scale:g}"
            results[label] = check(args.captures / label, scale, args.native, args.activation_native,
                                   require_hardware=args.require_hardware)
        x11, wayland = results[f"x11-{scale:g}"], results[f"wayland-{scale:g}"]
        for key in ("adapter", "driver", "device_type"):
            assert x11[key] == wayland[key], (scale, key)
        for name in x11["rgb_sha256"]:
            # The entire client area includes text and the status footer.
            assert x11["rgb_sha256"][name] == wayland["rgb_sha256"][name], (scale, name)
    report = {"capture_count": sum(len(run["rgb_sha256"]) for run in results.values()), "runs": results}
    print(json.dumps({k: v["swiftui"] for k, v in results.items()}, indent=2))
    if args.save:
        args.save.mkdir(exist_ok=True, parents=True)
        (args.save / "results.json").write_text(json.dumps(report, indent=2) + "\n")
        if 2 in scales:
            sheet(args.captures, args.save / "native-comparison.png", args.native)
        if 1 not in scales:
            return
        image(args.captures / "wayland-1/chart-regular.png").save(args.save / "wayland-chart.png")
        image(args.captures / "x11-1/steps-marker.png").save(args.save / "x11-foreground.png")


if __name__ == "__main__":
    main()
