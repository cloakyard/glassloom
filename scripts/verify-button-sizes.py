#!/usr/bin/env python3
"""Grade five glass button sizes from paired focused and unfocused frames."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

SIZES = ("Mini", "Small", "Regular", "Large", "Extra Large")
HEIGHT = (13, 20, 24, 28, 36)


def read(path):
    return json.loads(path.read_text())


def image(path, scale):
    with Image.open(path) as im:
        assert im.width == 360*scale and im.height in (340*scale, 341*scale), path
        return np.array(im.convert("RGB"), dtype=np.int16)


def crop(frame, i, scale):
    x, y = (90 + i % 2 * 180)*scale, (46 + i//2 * 62)*scale
    return frame[y-25*scale:y+25*scale, x-64*scale:x+64*scale]


def record(path, theme, scale=2, previous=False, linux=False, prominent=False):
    if linux:
        for i in range(10):
            receipt = read(path/f"focus-{i}.json")
            assert receipt == dict(names=["Route", "Soundings"]*5, status=f"Actions {(1<<(i+1))-1}"), receipt
    else:
        data = read(path/"sizes.json")
        assert data["keyboardNavigation"] and data["scale"] == scale
        assert not any(data[k] for k in ("increaseContrast", "reduceMotion", "reduceTransparency"))
        assert data["focus"] == {f"focus-{i}": i for i in range(10)}
        assert data["actions"] == dict({f"focus-{i}": (1<<i)-1 for i in range(10)}, alternate=1023)
    frames = [image(path/f"focus-{i}.png", scale) for i in range(10)]
    samples = []
    for i in range(10):
        focused = crop(frames[i], i, scale)
        rest = crop(frames[i^1], i, scale)
        # Adjacent focus targets are in the other column. Subtraction isolates
        # the focus ring even in Dark Aqua where the face nearly matches teal.
        diff = focused-rest
        text = rest[20*scale:30*scale, 54*scale:74*scale]
        assert (text.min() < 15 if theme == "light" and not prominent else text.max() > 235), (path, theme, i)
        mask = np.abs(diff).max(2) > 15
        y, x = np.where(mask)
        assert len(x) > 50*scale, (path, i, "no focus ring")
        width, height = (float(np.ptp(v)+1)/scale for v in (x, y))
        expected = 28 if previous else HEIGHT[i//2]
        assert abs(height-expected-7) <= 1, (path, i, height)
        assert abs(x.max()+x.min()+1-128*scale) <= 2*scale
        assert abs(y.max()+y.min()+1-50*scale) <= 2*scale
        samples.append(dict(width=width, height=height, mask=mask, diff=diff, rest=rest, focused=focused))
    return samples


def linux(root, theme):
    dimensions = {}
    for scale in (1, 2):
        for backend in ("x11", "wayland"):
            path = root/f"{backend}-{scale}"
            samples = record(path, theme, scale, linux=True)
            dimensions[path.name] = [[s["width"], s["height"]] for s in samples]
            if backend == "x11":
                first = samples
            else:
                for a, b in zip(first, samples):
                    for key in ("focused", "rest"):
                        assert np.array_equal(a[key], b[key]), (path, key)
    return dict(appearance=theme, focus_bounds_pt=dimensions, activations_per_run=10)


def mean(values):
    return round(float(np.mean(values)), 3)


def compare(native, actual, alternate, other):
    rows = {}
    for i, (a, b) in enumerate(zip(native, actual)):
        # Rim band from the native outer bounds, inset by the measured 3.5 pt ring.
        # Include the outside keyline and exclude the text in both labels.
        y, x = np.indices(a["mask"].shape)
        dx, dy = abs(x+0.5-128), abs(y+0.5-50)
        width, height = a["width"]-7, a["height"]-7
        rim = ((abs(dy-height) < 2.1) & (dx <= width/2)) | ((abs(dx-width) < 2.1) & (dy <= height/3))
        union = a["mask"] | b["mask"]
        name = SIZES[i//2]+(" Route" if i%2 == 0 else " Soundings")
        row = rows[name] = dict(
            swiftui_pt=[a["width"], a["height"]], gpui_pt=[b["width"], b["height"]],
            ring_iou=mean((a["mask"] & b["mask"])[union]),
            ring_rgb_mae=mean(abs(a["diff"]-b["diff"])[union]),
            rim_rgb_mae=mean(abs(a["rest"]-b["rest"])[rim]))
        if i != 9:  # The last button still has focus on the second background.
            row["plum_rim_rgb_mae"] = mean(abs(crop(alternate, i, 2)-crop(other, i, 2))[rim])
    totals = {key: mean([r[key] for r in rows.values() if key in r])
              for key in ("ring_iou", "ring_rgb_mae", "rim_rgb_mae", "plum_rim_rgb_mae")}
    return dict(**totals, rows=rows)


def board(path, a, b):
    page = Image.new("RGB", (800, 790), "#faf9f6")
    pen = ImageDraw.Draw(page)
    font = ImageFont.load_default(size=27)
    for col, (label, samples) in enumerate((("SwiftUI", a), ("GPUI", b))):
        x = 404*col
        pen.text((x+198, 26), label, anchor="mm", font=font, fill="#202321")
        for row, size in enumerate(SIZES):
            y = 50+148*row
            if not col:
                pen.text((400, y+24), size, anchor="mm", font=font, fill="#202321")
            # Preserve the native 2× pixels of each label and its full ring.
            route = samples[2*row]["rest"][:, 44:212]
            soundings = samples[2*row+1]["focused"][:, 14:242]
            strip = np.concatenate([route, soundings], axis=1)
            trim = 6 if row == 0 else 0  # Exclude the window decoration above Mini.
            page.paste(Image.fromarray(strip[trim:].astype("uint8")), (x, y+48+trim))
    page.save(path)


def mac(root, theme):
    paths = [root/theme/app for app in ("swiftui", "gpui")]
    os, other = [read(p/"sizes.json")["os"] for p in paths]
    assert os == other
    a, b = [record(p, theme) for p in paths]
    plum = [image(p/"alternate.png", 2) for p in paths]
    result = dict(os=os, **compare(a, b, *plum))
    for name, row in result["rows"].items():
        assert max(abs(x-y) for x, y in zip(row["swiftui_pt"], row["gpui_pt"])) <= 1, (name, row)
        assert row["ring_iou"] > .85 and row["rim_rgb_mae"] < 13, (name, row)
    assert result["ring_rgb_mae"] < 7 and result["plum_rim_rgb_mae"] < 13, result
    old = root/"baseline"/theme/"gpui"
    if (old/"sizes.json").exists():
        assert read(old/"sizes.json")["os"] == os
        result["previous"] = compare(a, record(old, theme, previous=True), plum[0], image(old/"alternate.png", 2))
        assert result["ring_iou"] > result["previous"]["ring_iou"]
        for key in ("ring_rgb_mae", "rim_rgb_mae", "plum_rim_rgb_mae"):
            assert result[key] < result["previous"][key]
    board(root/(theme+".png"), a, b)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--linux", choices=("light", "dark"))
    args = parser.parse_args()
    result = linux(args.root, args.linux) if args.linux else {t: mac(args.root, t) for t in ("light", "dark")}
    (args.root/"results.json").write_text(json.dumps(result, indent=2)+"\n")
    print("Button size checks passed", args.root)
