#!/usr/bin/env python3
"""Check visible item IDs, clipped edges, spans, pointer hits and GPUI construction logs."""
import argparse
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms

REFERENCE = Path(__file__).resolve().parents[1]/"evidence/interaction/collections"
# Measured first offsets in the stack and grid, in points from the content origin.
OFFSETS = {"initial": (0, 0), "center": (2820, 852), "end": (59736, 19752),
           "leading": (576, 192), "restored": (0, 0)}
STRIPS = {"v": (24, 36), "vg": (84, 36), "h": (244, 36), "hg": (244, 92)}


def read(path, scale, metal=False):
    with Image.open(path) as im:
        assert im.width == 520*scale and im.height in (352*scale, (352+int(metal))*scale), path
        image = im.convert("RGB")
        if "icc_profile" in im.info:
            source = ImageCms.getOpenProfile(io.BytesIO(im.info["icc_profile"]))
            image = ImageCms.profileToProfile(image, source, ImageCms.createProfile("sRGB"))
        return np.asarray(image, dtype=np.int16)[:352*scale]


def expected(stage):
    # Use an item ID per point so swapped colors, gaps and a single lost edge all fail.
    ids = np.full((352, 520), -1, dtype=int)
    visible = {}
    for name, (x, y) in STRIPS.items():
        grid = name.endswith("g")
        lanes = 3 if grid else 1
        offset = (0, 48)[int(grid)] if stage == "wheel" else OFFSETS[stage][int(grid)]
        visible[name] = []
        for index in range(1250):
            track, lane = divmod(index, lanes)
            start = track*48-offset
            near, far = max(0, start), min(256, start+40)
            if near >= far:
                continue
            visible[name].append(index)
            cross = lane*48
            if name.startswith("h"):
                ids[y+cross:y+cross+40, x+near:x+far] = index
            else:
                ids[y+near:y+far, x+cross:x+cross+40] = index
    for i in range(3):
        ids[244:272, 244+i*88:324+i*88] = i+1
    ids[280:308, 244:412] = 4
    ids[280:308, 420:500] = 5
    return ids, visible


def check_pixels(image, ids, theme, scale):
    colors = np.arange(1250)*397 % 1331
    palette = np.stack([24 + 20*((colors // n) % 11) for n in (1, 11, 121)], axis=1)
    palette = np.vstack((palette, [41 if theme == "dark" else 240]*3))
    # Omit window chrome. Test every device pixel, including the clipped ends and margins.
    target = palette[ids[30:324]].repeat(scale, axis=0).repeat(scale, axis=1)
    delta = abs(image[30*scale:324*scale]-target)
    # Adjacent palette values differ by 20. Allow ICC round-trip quantization.
    assert delta.max() <= 7, (delta.max(), np.unravel_index(delta.argmax(), delta.shape))


def inspect(folder, scale, theme, native=False, metal=False):
    built, hits, stages = set(), [], {}
    for stage in OFFSETS:
        ids, visible = expected(stage)
        image = read(folder/(stage+".png"), scale, metal)
        check_pixels(image, ids, theme, scale)
        if stage == "initial":
            initial = image
        if stage == "restored":
            assert np.array_equal(initial[30*scale:324*scale], image[30*scale:324*scale]), folder
        for name, (x, y) in STRIPS.items():
            center = 68 if name.endswith("g") else 20
            dx, dy = (128, center) if name.startswith("h") else (center, 128)
            hits.append(f"{name} {ids[y+dy, x+dx]}")
            built.update(f"{stage} {name} {i}" for i in visible[name])
        stages[stage] = {name: [values[0], values[-1]] for name, values in visible.items()}
    observed = (folder/"hits.txt").read_text().splitlines()
    assert observed == hits, (folder, observed, hits)
    if not native:
        actual = set((folder/"built.txt").read_text().splitlines())
        assert actual == built, (folder, sorted(actual ^ built)[:12])
    return dict(ranges=stages, hits=hits, **({} if native else {"distinct_builds_by_stage": len(built)}))


def compare(native, run):
    assert native["ranges"] == run["ranges"] and native["hits"] == run["hits"]
    peak = max(sum(last-first+1 for first, last in ranges.values()) for ranges in run["ranges"].values())
    return dict(states=len(OFFSETS), matched_clicks=len(run["hits"]), max_visible=peak,
                source_items=5000, restored=True, mismatched_item_pixels=0)


def mac(root, theme):
    folder = root/theme
    conditions = json.loads((folder/"swiftui/conditions.json").read_text())
    assert conditions["scale"] == 2 and conditions["keyWindow"]
    assert conditions["appearance"] == ("NSAppearanceNameDarkAqua" if theme == "dark" else "NSAppearanceNameAqua")
    assert not any(conditions[k] for k in ("increaseContrast", "reduceTransparency", "reduceMotion"))
    windows = json.loads((folder/"gpui/conditions.json").read_text())
    for state in (*OFFSETS, "wheel", "reverse"):
        window = windows[state+".png"]
        assert window["applicationActive"] and window["mainWindow"]
        assert all(window[k] == v for k, v in conditions.items())
    native = inspect(folder/"swiftui", 2, theme, native=True)
    gpui = inspect(folder/"gpui", 2, theme, metal=True)
    for app in ("swiftui", "gpui"):
        def frame(name):
            return read(folder/app/(name+".png"), 2, app == "gpui")
        check_pixels(frame("wheel"), expected("wheel")[0], theme, 2)
        assert np.array_equal(frame("initial")[60:648], frame("reverse")[60:648]), (theme, app)
    return dict(os=conditions["os"], swiftui=native, gpui=gpui, score=compare(native, gpui),
                wheel=dict(grid_displacement_pt=48, unchanged_stacks=True, restored=True))


def linux(root, theme, reference=REFERENCE):
    native = mac(reference, theme)["swiftui"]
    report = {}
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            folder = root/f"{backend}-{scale}"
            run = inspect(folder, scale, theme)
            device = next(line.split("=", 1)[1].strip() for line in (folder/"vulkan.txt").read_text().splitlines()
                          if "deviceName" in line)
            report[folder.name] = dict(adapter=device, score=compare(native, run), **run)
    return report


def web(root):
    scores = {}
    for theme in ("light", "dark"):
        native = mac(REFERENCE, theme)["swiftui"]
        for scale in (1, 2):
            key = f"{theme}-{scale}"
            folder = root/key
            trial = inspect(folder, scale, theme)
            check_pixels(read(folder/"wheel.png", scale), expected("wheel")[0], theme, scale)
            assert np.array_equal(read(folder/"initial.png", scale), read(folder/"reverse.png", scale)), key
            scores[key] = dict(**compare(native, trial), mounted_by_stage=trial["distinct_builds_by_stage"],
                               grid_wheel_px=48, unchanged_stacks=True, reverse_restored=True)
    return scores


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--linux", choices=("light", "dark"))
    parser.add_argument("--web", action="store_true")
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    if args.web:
        print(json.dumps(web(args.root)))
        raise SystemExit
    report = linux(args.root, args.linux) if args.linux else {t: mac(args.root, t) for t in ("light", "dark")}
    path = args.root/"results.json"
    if args.check_recorded:
        assert report == json.loads(path.read_text()), path
    else:
        path.write_text(json.dumps(report, indent=2)+"\n")
    for label, row in report.items():
        print("Collection layout", label, row["score"])
