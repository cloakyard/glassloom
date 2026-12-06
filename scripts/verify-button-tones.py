#!/usr/bin/env python3
"""Measure disabled glyphs and unfocused glass rims on four backdrops."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from button_frames import STOPS, read, ring

COLORS = ("teal", "graphite", "ivory", "plum")
NAMES = [f"{c}-{s}" for c in COLORS for s in ("enabled", "disabled")]
# SwiftUI face widths in points, measured from the 2× focus rings in the size study.
WIDTHS = (41.5, 62.5, 50.5, 75.5, 59.5, 88, 63.5, 92, 71.5, 100)
HEIGHTS = (13, 20, 24, 28, 36)


def load(path, theme, linux=False):
    data = read(path)
    scale = data["scale"]
    if linux:
        assert path.name == f"{data['backend']}-{scale}"
    else:
        assert scale == 2 and data["dark"] == (theme == "dark")
        assert not any(data[k] for k in ("keyboardNavigation", "increaseContrast",
                                         "reduceMotion", "reduceTransparency"))
    assert [p["name"] for p in data["phases"]] == NAMES
    images = {}
    for phase in data["phases"]:
        name = phase["name"]
        assert phase["actions"] == 0
        if linux:
            assert phase["focused"] == []
            assert phase["clickable"] == (list(range(10)) if name.endswith("enabled") else [])
        else:
            assert phase["focus"] == -1
        with Image.open(path/(name+".png")) as im:
            assert im.width == 360*scale and im.height in (340*scale, 341*scale)
            frame = np.array(im.convert("RGB"), dtype=np.int16)
        assert not ring(frame, scale), (path, name, "unexpected focus")
        images[name] = frame
    return images


def samples(images, color, theme, scale, disabled_strokes=False):
    a, b = [images[color+"-"+state] for state in ("enabled", "disabled")]
    # The Mac captures are in display color space. Linux returns sRGB.
    background = a[60*scale, 180*scale]
    assert np.array_equal(background, b[60*scale, 180*scale])
    assert np.max(abs(background - dict(teal=[56,143,163], graphite=[37,40,48],
                                       ivory=[238,231,214], plum=[163,97,122])[color])) <= 26
    out = []
    for i, width in enumerate(WIDTHS):
        x, y = (90+180*(i%2))*scale, (46+62*(i//2))*scale
        height = HEIGHTS[i//2]
        # Measure dense strokes separately in each renderer so different
        # glyph shapes do not require pixel alignment.
        patches = [f[y-4*scale:y+4*scale, x-12*scale:x+12*scale].reshape(-1, 3) for f in (a, b)]
        enabled, disabled = patches
        sign = 1 if theme == "dark" else -1
        # With light glass, enabled strokes clip to black before reaching
        # full coverage. The disabled label preserves the stroke ordering.
        reference = disabled if disabled_strokes else enabled
        mask = np.argsort(-sign*reference.mean(1))[:len(enabled)//25]
        ink = disabled[mask].mean(0)
        # Flat pixels that did not change give the local glass color.
        unchanged = enabled[(enabled == disabled).all(1)]
        assert len(unchanged) > 0, (i, color, "no face pixels")
        face = np.median(unchanged, axis=0)
        assert np.isfinite(face).all() and ((enabled[mask].mean(0)-ink)*sign).mean() > 5, (i, color, theme)
        delta = (ink-face)*sign
        assert delta.mean() > 8, (i, color, theme, delta)
        # Same four straight edge strips as verify-button-sizes. Keep the
        # outside keyline and inside reflection and exclude the corner arcs.
        box = (slice(y-23*scale, y+23*scale), slice(x-60*scale, x+60*scale))
        dy, dx = np.indices(a[box].shape[:2])
        dx, dy = abs((dx+.5)/scale-60), abs((dy+.5)/scale-23)
        crest = (abs(dy-height/2) < 1.05) & (dx <= width/4)
        rim = crest | ((abs(dx-width/2) < 1.05) & (dy <= height/6))
        assert np.max(abs(a[box][rim]-b[box][rim])) <= 2, (color, i, "rim changed")
        out.append(dict(ink=ink, face=face, delta=delta, rim=a[box][rim], crest=a[box][crest]))
    return out


def mean(v):
    return round(float(np.mean(v)), 3)


def compare(native, actual):
    rows = {}
    for name, a, b in zip(STOPS, native, actual, strict=True):
        rows[name] = {key: mean(abs(a[key]-b[key])) for key in ("ink", "face", "rim", "crest")}
    return dict(mae={k: mean([row[k] for row in rows.values()]) for k in rows[STOPS[0]]}, rows=rows)


def mac(root, theme, disabled_strokes=False):
    apps = ["swiftui", "gpui"]
    if (root/theme/"previous"/"focus.json").is_file():
        apps.append("previous")
    os = read(root/theme/"swiftui")["os"]
    assert all(read(root/theme/app)["os"] == os for app in apps)
    images = {app: load(root/theme/app, theme) for app in apps}
    results = {}
    for color in COLORS:
        measured = {app: samples(frames, color, theme, 2, disabled_strokes) for app, frames in images.items()}
        results[color] = {app: compare(measured["swiftui"], measured[app]) for app in apps[1:]}
        if disabled_strokes:
            legacy = {app: samples(frames, color, theme, 2) for app, frames in images.items()}
            for app in apps[1:]:
                old = compare(legacy["swiftui"], legacy[app])
                results[color][app]["mae"]["legacy_ink"] = old["mae"]["ink"]
                for name, row in old["rows"].items():
                    results[color][app]["rows"][name]["legacy_ink"] = row["ink"]
        current = results[color]["gpui"]["mae"]
        assert current["ink"] < 7 and current["face"] < 6 and current["rim"] < 10, (theme, color, current)
        if theme == "dark":
            assert current["crest"] < 5, (theme, color, current)
        if "previous" in apps:
            old = results[color]["previous"]["mae"]
            assert current["ink"] < old["ink"], (theme, color)
            assert current["rim"] <= old["rim"] + 0.1, (theme, color)
    totals = {app: {key: mean([row[app]["mae"][key] for row in results.values()])
                    for key in ("ink", "face", "rim", "crest")} for app in apps[1:]}
    board(root/(theme+".png"), images)
    report = dict(os=os, mean_rgb_error=totals, backdrops=results)
    if disabled_strokes:
        report["stroke_reference"] = "disabled"
    return report


def board(path, images):
    page = Image.new("RGB", (800, 816), "#faf9f6")
    pen = ImageDraw.Draw(page)
    font = ImageFont.load_default(size=24)
    for j, app in enumerate(("swiftui", "previous", "gpui") if "previous" in images else ("swiftui", "gpui")):
        count = len(images)
        x = (2*j+1)*400//count
        label = dict(swiftui="SwiftUI", previous="GPUI before", gpui="GPUI now")[app]
        pen.text((x, 24), label, anchor="mm", font=font, fill="#202321")
        for i, color in enumerate(COLORS):
            y = 48+i*192
            if not j:
                title = color.title() + (" · held out" if color == "plum" else "")
                pen.text((400, y+23), title, anchor="mm", font=font, fill="#202321")
            # Preserve the original 2× pixels of Large Soundings.
            for k, state in enumerate(("enabled", "disabled")):
                crop = images[app][color+"-"+state][428:500, 410:670]
                page.paste(Image.fromarray(crop.astype("uint8")), (x-130, y+46+k*72))
    page.save(path)


def linux(root, theme, disabled_strokes=False):
    results = {}
    for scale in (1, 2):
        for backend in ("x11", "wayland"):
            path = root/f"{backend}-{scale}"
            images = load(path, theme, linux=True)
            levels = {}
            for color in COLORS:
                values = samples(images, color, theme, scale, disabled_strokes)
                levels[color] = [mean(v["delta"]) for v in values]
                offset = 51 if theme == "dark" else (76.5 if disabled_strokes else 72)
                assert max(abs(x-offset) for x in levels[color]) < 7, (path, color, levels[color])
            results[path.name] = levels
            if backend == "x11":
                first = images
            else:
                for name in NAMES:
                    assert np.array_equal(first[name][:, 40*scale:320*scale], images[name][:, 40*scale:320*scale]), (path, name)
    return dict(appearance=theme, label_offsets=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--linux", choices=("light", "dark"))
    parser.add_argument("--disabled-strokes", action="store_true",
                        help="Use the disabled reference for current builds. Omit for the original study.")
    args = parser.parse_args()
    result = linux(args.root, args.linux, args.disabled_strokes) if args.linux else {
        t: mac(args.root, t, args.disabled_strokes) for t in ("light", "dark")}
    (args.root/"results.json").write_text(json.dumps(result, indent=2)+"\n")
    print("Button tone checks passed", args.root)
