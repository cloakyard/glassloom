"""Compare settled SwiftUI and GPUI indicator pictures and external value readings."""
import argparse
import json
from pathlib import Path

import numpy as np
from fixture import read_rgb

ARCHIVE = Path(__file__).resolve().parents[1]/"evidence/interaction/indicators"
LEVELS = [0, 1, 25, 50, 73, 99, 100, 37, 0, 73, 25, 0]
# Exact visible track boxes in points. Do not dilute scores with label padding.
BOXES = {"Download": (60, 66, 240, 8), "Sync": (164, 114, 32, 32),
         "Capacity": (60, 182, 240, 16), "Reserve": (151, 241, 58, 58)}


def check_values(nodes, source, level):
    assert nodes.keys() == BOXES.keys(), nodes
    for name, node in nodes.items():
        gauge = name in ("Capacity", "Reserve")
        if source == "linux":
            role = "level bar" if gauge else "progress bar"
        else:
            role = "AXProgressIndicator"
            if gauge:
                role = "AXUnknown" if source == "swiftui" else "AXLevelIndicator"
            assert node["writable"] is False and node["actions"] == [], node
        assert node["role"] == role and node["min"] == 0 and node["max"] == 1, node
        assert abs(node["value"]-level/100) < 1e-6, (source, name, node, level)


def frames(folder, theme, scale, source, read_frame=read_rgb):
    data = json.loads((folder/"input.json").read_text())
    assert data["scale"] == scale, folder
    if source == "linux":
        assert folder.name == f'{data["backend"]}-{scale}' and len(data["frames"]) == len(LEVELS)
    else:
        assert data["levels"] == LEVELS
        assert not any(data[k] for k in ("increaseContrast", "reduceTransparency", "reduceMotion"))
    images = {name: [] for name in BOXES}
    for i, level in enumerate(LEVELS):
        nodes = data["frames"][i] if source == "linux" else json.loads((folder/f"ax-{i}.json").read_text())
        check_values(nodes, source, level)
        frame = read_frame(folder, f"frame-{i}")
        assert frame.shape == ((341 if source == "gpui" else 340)*scale, 360*scale, 3), folder
        for name, (x, y, width, height) in BOXES.items():
            crop = frame[y*scale:(y+height)*scale, x*scale:(x+width)*scale]
            images[name].append(crop)
            if level == 0 and name in ("Download", "Capacity"):
                track = crop[height*scale//2, width*scale//2]
                diff = float((track-frame[45*scale, 30*scale]).mean())
                assert diff > 6 if theme == "dark" else diff < -4, (folder, i, diff)
    for name, crops in images.items():
        for i in (8, 11):
            assert np.abs(crops[i]-crops[0]).mean() < 0.5, (folder, name, "reset", i)
    return images, {name: node["role"] for name, node in nodes.items()}


def coverage(crop):
    # Both tints have a strong red component against the teal scene.
    return crop[:, :, 0] - crop[:, :, 2] > 32


def compare(native, rendered, scale, mac):
    results = {}
    for name, expected in native.items():
        errors, mismatch = [], []
        for i, (a, b) in enumerate(zip(expected, rendered[name], strict=True)):
            if scale == 1:
                h, w, _ = a.shape
                a = a.reshape(h//2, 2, w//2, 2, 3).mean(axis=(1, 3))
            mask = coverage(b)
            # Correct area alone could hide a reversed bar or a counterclockwise ring.
            delta = float(np.mean(coverage(a) != mask))
            mismatch.append(round(delta*100, 3))
            assert delta < (0.08 if scale == 1 else 0.05), (name, i, delta)
            if LEVELS[i] == 0:
                assert bool(mask.any()) == (name == "Download"), (name, i, "empty")
            elif LEVELS[i] == 1:
                assert mask.any(), (name, i, "missing first increment")
            if LEVELS[i] >= 25:
                assert mask.any(), (name, i)
                rgb = np.median(b[mask], axis=0)
                assert (rgb[1] < rgb[2]) == (i in (9, 10)), (name, i, rgb)
            if mac:
                error = float(np.abs(a-b).mean())
                assert error < (5 if name == "Sync" else 2), (name, i, error)
                errors.append(round(error, 3))
        results[name] = dict(maskMismatchPercent=mismatch)
        if mac:
            results[name].update(rgbMAE=errors, meanRGB=round(sum(errors)/len(errors), 3))
    return results


def verify(root, linux=None):
    report = {"levels": LEVELS, "roseFrames": [9, 10]}
    for theme in ([linux] if linux else ["light", "dark"]):
        reference = (ARCHIVE if linux else root)/theme/"swiftui"
        native, roles = frames(reference, theme, 2, "swiftui")
        if linux:
            for backend in ("wayland", "x11"):
                for scale in (1, 2):
                    folder = root/f"{backend}-{scale}"
                    rust, linux_roles = frames(folder, theme, scale, "linux")
                    adapter = next(line.split("=", 1)[1].strip() for line in (folder/"vulkan.txt").read_text().splitlines()
                                   if line.strip().startswith("deviceName"))
                    report[folder.name] = dict(appearance=theme, adapter=adapter, roles=linux_roles,
                                               comparisons=compare(native, rust, scale, False))
        else:
            rendered = root/theme/"gpui"
            rust, rust_roles = frames(rendered, theme, 2, "gpui")
            os = json.loads((reference/"input.json").read_text())["os"]
            assert os == json.loads((rendered/"input.json").read_text())["os"]
            report[theme] = dict(os=os, swiftui=roles, gpui=rust_roles,
                                 comparisons=compare(native, rust, 2, True))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--linux", choices=("light", "dark"))
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    report = verify(args.root, args.linux)
    path = args.root/"results.json"
    if args.check_recorded:
        assert json.loads(path.read_text()) == report, path
    else:
        path.write_text(json.dumps(report, indent=2, sort_keys=True)+"\n")
    print("Indicator frames and accessibility values passed", args.linux or "macOS", args.root)
