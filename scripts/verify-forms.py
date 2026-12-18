#!/usr/bin/env python3
"""Compare form alignment separately from text rasterization and switch response."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

REFERENCE = Path(__file__).resolve().parents[1]/"evidence/interaction/forms"
STATES = ("wide", "compact", "mirrored", "settings", "silent", "enabled", "restored")
HITS = ("sounds-false sounds-true outer inner nested group-a group-a group-b sibling "
        "first-label first second-label second third-label third label value").split()


def read(path, scale, metal=False):
    with Image.open(path) as im:
        y = 32*scale if metal else 0
        assert im.width == 520*scale and im.height-y in (352*scale, (352+int(metal))*scale), path
        return np.asarray(im.convert("RGB"), dtype=np.int16)[y:y+352*scale]


def bounds(mask, scale, left=0, top=0):
    y, x = np.where(mask)
    assert x.size, ("missing ink", left, top)
    return [float(x.min()/scale+left), float(y.min()/scale+top),
            float((x.max()+1)/scale+left), float((y.max()+1)/scale+top)]


def geometry(image, scale, theme):
    r, g, b = image.transpose(2, 0, 1)
    tiles = {}
    for mask, names in [
        ((r-g > 90) & (r-b > 90), ("outer", "group-a", "first-label", "third-label", "label")),
        ((g-r > 70) & (g-b > 35), ("inner", "group-b", "second-label", "value")),
        ((b-r > 90) & (b-g > 65), ("nested", "sibling", "first", "second", "third")),
    ]:
        # Locate connected horizontal bands without assuming column widths or direction.
        y = np.flatnonzero(mask.any(axis=1))
        bands = np.split(y, np.flatnonzero(np.diff(y) != 1)+1)
        assert len(bands) == len(names), names
        for name, band in zip(names, bands):
            pixels = mask[band]
            assert pixels.sum() == len(band)*(1+np.ptp(np.flatnonzero(pixels.any(axis=0)))), name
            tiles[name] = bounds(pixels, scale, top=band[0]/scale)
    # At x=200 neither header nor the nested content overlaps the background.
    profile = image[:96*scale, 200*scale, 0]
    steps = np.flatnonzero(np.diff(profile[8*scale:]))+1+8*scale
    assert len(steps) == 4, steps
    levels = [int(profile[i]) for i in [8*scale, steps[0], steps[1]]]
    sign = 1 if theme == "dark" else -1
    assert all(4 <= sign*(b-a) <= 10 for a, b in zip(levels, levels[1:])), levels
    # A common scanline crosses the straight sides of both boxes.
    line = image[67*scale].mean(axis=1)
    sides = []
    for threshold in (3, 10):
        x = np.flatnonzero(abs(line-line[10*scale]) > threshold)
        sides.extend([float(x.min()/scale), float((x.max()+1)/scale)])
    return dict(tiles=tiles, background_edges_pt=(steps/scale).tolist(), sides_pt=sides, levels=levels)


def settings(image, scale):
    strip = image[201*scale:208*scale, 175*scale:242*scale]
    whites = np.flatnonzero(strip.min(axis=2).mean(axis=0) > 245)
    assert 29*scale <= len(whites) <= 32*scale and np.all(np.diff(whites) == 1), whites
    thumb = float(175+(whites[0]+whites[-1]+1)/(2*scale))
    return thumb, int(np.count_nonzero(strip[:, :, 2]-strip[:, :, 0] > 110))


def typography(image, scale, theme, x):
    # Split each line at the column break derived from its own switch.
    ink = image.max(axis=2) < 142 if theme == "light" else image.min(axis=2) > 130
    result = {}
    for name, left, y, right, bottom in [
        ("title", 75, 114, 245, 134), ("delivery", 88, 146, x-2, 169),
        ("immediately", x, 146, 325, 169), ("preview", 88, 169, x-2, 188),
        ("unlocked", x, 169, 325, 188), ("sounds", 88, 188, x-2, 222),
    ]:
        crop = ink[y*scale:bottom*scale, int(left*scale):int(right*scale)]
        result[name] = bounds(crop, scale, left, y)
    return result


def inspect(folder, scale, theme, metal=False):
    hits = (folder/"hits.txt").read_text().splitlines()
    assert hits == HITS, (folder, hits)
    states, centers = {}, []
    for name in STATES:
        image = read(folder/(name+".png"), scale, metal)
        if name in ("settings", "silent", "enabled"):
            center, blue = settings(image, scale)
            assert (blue > 50*scale*scale) == (name != "silent"), (name, blue)
            centers.append(center)
            if name == "settings":
                text = typography(image, scale, theme, center-36)
                initial = image
            if name == "enabled" and folder.name != "swiftui":
                assert np.array_equal(initial, image), (folder, "switch return")
        elif name == "restored":
            drift = int(abs(wide[8*scale:336*scale]-image[8*scale:336*scale]).max())
            assert drift <= (3 if folder.name == "swiftui" else 0), (folder, drift)
        else:
            states[name] = geometry(image, scale, theme)
            if name == "wide":
                wide = image
    assert centers == [centers[0], centers[0]-18, centers[0]], centers
    return dict(states=states, hits=hits, text=text, thumb_centers_pt=centers, restoration_max_rgb=drift)


def error(a, b):
    return max(abs(x-y) for x, y in zip(a, b, strict=True))


def compare_geometry(native, trial):
    edge = fill = 0
    for name, ref in native["states"].items():
        got = trial["states"][name]
        for key, tile in ref["tiles"].items():
            edge = max(edge, error(tile, got["tiles"][key]))
        edge = max(edge, error(ref["background_edges_pt"], got["background_edges_pt"]),
                   error(ref["sides_pt"], got["sides_pt"]))
        fill = max(fill, error(ref["levels"], got["levels"]))
    assert edge == 0 and fill <= 2, (edge, fill)
    return dict(max_edge_error_pt=edge, max_fill_error=fill)


def compare(native, trial):
    geometry_score = compare_geometry(native, trial)
    text = max(error(v, trial["text"][k]) for k, v in native["text"].items())
    switch = error(native["thumb_centers_pt"], trial["thumb_centers_pt"])
    assert text <= 14 and switch <= 6, (text, switch)
    return dict(**geometry_score, max_text_edge_error_pt=text,
                switch_offset_pt=switch, travel_pt=trial["thumb_centers_pt"][0]-trial["thumb_centers_pt"][1],
                matched_events=len(trial["hits"]), restored=trial["restoration_max_rgb"] == 0)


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
    return dict(os=conditions["os"], swiftui=native, gpui=gpui, score=compare(native, gpui))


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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--linux", choices=("light", "dark"))
    mode.add_argument("--web", choices=("light", "dark"))
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    if args.web:
        ref = inspect(REFERENCE/args.web/"swiftui", 2, args.web)
        hits = (args.root/"hits.txt").read_text().splitlines()
        assert hits == ref["hits"][2:], hits  # switch states belong to Settings
        frames = {state: read(args.root/(state+".png"), 2) for state in (*ref["states"], "restored")}
        assert np.array_equal(frames.pop("restored"), frames["wide"])
        trial = dict(states={s: geometry(frame, 2, args.web) for s, frame in frames.items()})
        print(json.dumps(dict(**compare_geometry(ref, trial), hits=hits, restored=True)))
        raise SystemExit
    report = linux(args.root, args.linux) if args.linux else {t: mac(args.root, t) for t in ("light", "dark")}
    path = args.root/"results.json"
    if args.check_recorded:
        assert report == json.loads(path.read_text()), path
    else:
        path.write_text(json.dumps(report, indent=2)+"\n")
    for label, row in report.items():
        print("Forms", label, row["score"])
