#!/usr/bin/env python3
"""Grade the sidebar's bound selection independently of its visible highlight."""
import argparse
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT/"evidence/interaction/sidebar"
STEPS = [line.split(":")[0] for line in (ROOT/"reference/interaction/sidebar.steps").read_text().splitlines()]
# An independent oracle guards against both implementations losing the same edit or key.
SELECTIONS = [1, 2, 2, 2, 2, 2, 3, 3, 3, 4, 4, 4, 4, 8, 7, 7, 7, 7, 9, 7]
BADGES = {1: 12, 4: 5, 8: 3, 10: 103}
EXTRA = ["ax-open", "ax-select"]


def layout(name):
    favorites = {"moved": [2, 1], "inserted": [10, 2, 1], "removed": [2, 1]}.get(name, [1, 2])
    local = name in ("expanded", "repeat", "recent")
    projects = name in ("projects", "design", "icons", "parent", "reopened", "collapsed",
                        "sibling", "previous", *EXTRA)
    design = name in ("design", "icons", "parent", "reopened", *EXTRA)
    rows = [0, *favorites, 0, 3] + ([4, 5] if local else []) + [6]
    if projects:
        rows.extend([7, 8, 9] if design else [7, 9])
    return rows, {3: local, 6: projects, 7: design}


def read(path, scale, metal=False, height=352):
    with Image.open(path) as im:
        assert im.width == 520*scale and im.height in (((height+32)*scale, (height+33)*scale) if metal else (height*scale,)), path
        rgb = im.convert("RGB")
        if "icc_profile" in im.info:
            profile = ImageCms.getOpenProfile(io.BytesIO(im.info["icc_profile"]))
            rgb = ImageCms.profileToProfile(rgb, profile, ImageCms.createProfile("sRGB"))
        if metal and "A" in im.getbands():
            # Unpremultiplying a translucent window corner can turn a
            # neutral 1/255-coverage pixel into (255, 0, 0). Measure its
            # contribution over black before looking for opaque markers.
            rgb = Image.composite(rgb, Image.new("RGB", im.size), im.getchannel("A"))
        y = 32*scale if metal else 0
        return np.asarray(rgb.crop((0, y, 248*scale, y+height*scale)), dtype=np.int16)


def measure(image, scale, name, selected, theme, *, count_badge_digits=False, palette=None,
            projection=None, badges=BADGES):
    rows, branches = layout(name) if projection is None else projection
    bg = image[316*scale, 170*scale]
    dark = theme == "dark"
    expected_bg = palette["background"] if palette else ([69, 69, 70] if dark else [223, 223, 224])
    assert abs(bg - expected_bg).max() <= 3, (name, bg, expected_bg)
    # The quiet vertical strip is clear of all labels and badges.
    strip = image[:, 170*scale]
    # The Mac title bar leaves a one-device-pixel rule at the content boundary.
    hit = np.flatnonzero(abs(strip[scale:]-bg).max(axis=1) > 12) + scale
    if selected in rows:
        top = rows.index(selected)*32
        assert np.array_equal(hit, np.arange(top*scale, (top+32)*scale)), (name, selected, hit.size)
        color = strip[(top+16)*scale]
        edge = np.flatnonzero(abs(image[(top+16)*scale]-bg).max(axis=1) > 12)
        assert edge[0] == 10*scale and edge[-1]+1 == 238*scale, (name, edge[0], edge[-1])
        if palette:
            expected = palette["inactive" if name == "initial" else "active"]
            assert abs(color - expected).max() <= 3, (name, color, expected)
        elif name == "initial":
            assert np.ptp(color) < 4
        else:
            assert color[2] > 220 and color[0] < 30, (name, color)
        highlight = top+16
    else:
        assert hit.size == 0, (name, hit.size)
        highlight = None

    def region(x, y, w, h):
        return image[y*scale:(y+h)*scale, x*scale:(x+w)*scale]

    markers = (image[:, :, 0] > 205) & (image[:, :, 1] < 78)
    metrics = {}
    for slot, row in enumerate(rows):
        y = 16+32*slot
        if row == 0:
            ink = abs(region(12, y-4, 100, 18)-bg).max(axis=2) > 24
            yy, xx = np.where(ink)
            assert len(xx) and 13 <= 12+xx.min()/scale <= 16, (name, slot)
            metrics["header"+str(slot)] = round(float(y-4+(yy.min()+yy.max()+1)/(2*scale)), 2)
            continue
        x = 31+12*({4: 1, 5: 1, 7: 1, 8: 2, 9: 1}.get(row, 0))
        yy, xx = np.nonzero(markers[(y-16)*scale:(y+16)*scale])
        assert len(xx), (name, row)
        assert (xx.min(), xx.max()+1, yy.min(), yy.max()+1) == ((x-6)*scale, (x+6)*scale, 10*scale, 22*scale), (name, row, xx.min(), yy.min())
        assert abs(int(image[y*scale, x*scale, 2])-23*row) <= 4, (name, row, "wrong identity")
        fill = image[y*scale, 170*scale]
        if row in branches:
            arrow = abs(region(x-19, y-6, 12, 12)-fill).max(axis=2) > 42
            ay, ax = np.where(arrow)
            assert len(ax) and (np.ptp(ax) > np.ptp(ay)) == branches[row], (name, row, "chevron")
        label = abs(region(x+10, y-11, 90, 22)-fill).max(axis=2) > 48
        ly, lx = np.where(label)
        assert len(lx) and 12 <= 10+lx.min()/scale <= 17, (name, row, "label")
        badge = abs(region(195, y-10, 39, 20)-fill).max(axis=2) > 42
        by, bx = np.where(badge)
        assert bool(len(bx)) == bool(badges.get(row)), (name, row, "badge")
        if len(bx):
            width = (bx.max()-bx.min()+1)/scale
            digits = len(str(badges[row]))
            if count_badge_digits:
                # Segoe UI has proportional figures. Separate the painted digit columns.
                columns = np.flatnonzero(badge.any(axis=0))
                assert 1 + np.count_nonzero(np.diff(columns) > 1) == digits, (name, row, columns)
                metrics["digit_width" + str(row)] = float(width)
            else:
                assert abs(width-6*digits) <= 3, (name, row, width)
            metrics["badge"+str(row)] = float(195+(bx.max()+1)/scale)
    assert not markers[len(rows)*32*scale:].any(), (name, "orphan row")
    return dict(rows=rows, highlight_y=highlight, metrics=metrics)


def access(folder):
    report = json.loads((folder/"access.json").read_text())
    for name in ("before", *EXTRA):
        entries = report[name]
        current = "Icons" if name == "ax-select" else "Design"
        assert [r["name"] for r in entries if r["selected"]] == [current]
        assert [r["name"] for r in entries if r["focused"]] == [current]
        expected = ["Design"] if name == "before" else ["Design", "Icons"]
        assert [r["name"] for r in entries if r["role"] == "tree item"] == expected
        assert [r["name"] for r in entries if r["role"] == "button"] == [
            "Expand Design" if name == "before" else "Collapse Design"]
    return dict(actions=2, expanded_flag=next(r["expanded"] for r in report["ax-open"] if r["name"] == "Design"))


def inspect(folder, scale, theme, native=False, metal=False, *, palette=None):
    linux = not (native or metal)
    names = STEPS + (EXTRA if linux else [])
    selections = SELECTIONS + ([7, 8] if linux else [])
    log = (folder/"state.txt").read_text().splitlines()
    results = {}
    assert len(names) == len(selections)
    # SwiftUI samples the binding after every input. GPUI reports the initial
    # state and changes. Repeating Right must not fire a second callback.
    expected = [(name+" " if native else "")+f"{selected} {int(layout(name)[1][3])}"
                for name, selected in zip(names, selections) if native or name != "repeat"]
    assert log == expected, (folder, log)
    for name, selected in zip(names, selections):
        image = read(folder/(name+".png"), scale, metal)
        results[name] = measure(image, scale, name, selected, theme, palette=palette)
    return dict(states=results, **({"access": access(folder)} if linux else {}))


def compare(native, run):
    header = badge = 0
    for name, state in run["states"].items():
        ref = native["states"][{"ax-open": "parent", "ax-select": "icons"}.get(name, name)]
        assert state["rows"] == ref["rows"] and state["highlight_y"] == ref["highlight_y"]
        for field, value in ref["metrics"].items():
            delta = abs(value-state["metrics"][field])
            if field.startswith("header"):
                header = max(header, delta)
            else:
                badge = max(badge, delta)
    assert header <= 1 and badge <= 1, (header, badge)
    return dict(matched_states=len(STEPS), hidden_selections=sum(s["highlight_y"] is None for s in native["states"].values()),
                max_header_center_error_pt=header, max_badge_edge_error_pt=badge)


def colors(folder, metal, scale):
    def sample(name, y):
        return read(folder / (name + ".png"), scale, metal)[y * scale, 170 * scale].tolist()

    return dict(background=sample("initial", 316), inactive=sample("initial", 48), active=sample("saved", 80))


def mac(root, theme):
    folder = root/theme
    conditions = json.loads((folder/"swiftui/conditions.json").read_text())
    assert conditions["scale"] == 2 and conditions["keyWindow"]
    assert conditions["appearance"] == ("NSAppearanceNameDarkAqua" if theme == "dark" else "NSAppearanceNameAqua")
    assert not any(conditions[k] for k in ("increaseContrast", "reduceTransparency", "reduceMotion"))
    windows = json.loads((folder/"gpui/conditions.json").read_text())
    for state in STEPS:
        window = windows[state+".png"]
        assert window["applicationActive"] and window["mainWindow"]
        assert all(window[k] == v for k, v in conditions.items())
    # Standard sidebar fills changed between native captures. Compare every
    # state to the same three SwiftUI samples, including inactive selection.
    palette = colors(folder/"swiftui", False, 2)
    assert np.ptp(palette["inactive"]) < 4
    assert palette["active"][2] > 220 and palette["active"][0] < 30
    native = inspect(folder/"swiftui", 2, theme, native=True, palette=palette)
    gpui = inspect(folder/"gpui", 2, theme, metal=True, palette=palette)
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
        print("Sidebar", label, row["score"])
