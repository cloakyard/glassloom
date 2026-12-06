#!/usr/bin/env python3
"""Verify each visible sheet, its focus ring, and independent action counts."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from sheet_pixels import check, frame, read

# 1 opener, 2 Cancel, 3 primary, 4 Layers, 5 Places
FOCUS = dict(rest=1, parent=2, review=3, child=2, tab=3, wrap=2, outside=2, back=3,
             reopen=2, apply=3, close=1, again=2, remove=2, fallback=4, activate=4, next=5, other=5)
CHILD = {"child", "tab", "wrap", "outside", "reopen"}
LINUX = [n for n in FOCUS if n not in ("rest", "outside")]


def expected(steps):
    state = dict(opens=0, reviews=0, applied=0, declined=0, cancelled=0, places=0, layers=0)
    for name in steps:
        for key, events in dict(opens=("parent", "again"), reviews=("child", "reopen"),
                                applied=("apply",), declined=("back",), cancelled=("close", "fallback"),
                                places=("other",), layers=("activate",)).items():
            state[key] += name in events
        yield name, dict(**state, open=FOCUS[name] in (2, 3), reviewing=name in CHILD, focus=FOCUS[name])


def pixels(path, name, dark, scale):
    image = frame(path, name)
    focus = FOCUS[name]
    if focus in (2, 3):
        check(image, focus, dark, scale, (path, name))
    else:
        assert image.shape[:2] in ((340*scale, 360*scale), (341*scale, 360*scale))
        assert np.ptp(image[85*scale:255*scale], axis=(0, 1)).max() < 4, (path, name)
        for code, x in ((1, 180), (4, 294), (5, 66)):
            r, g, b = image[269*scale, x*scale]
            assert (b-r > 100 and b-g > 35) == (code == focus), (path, name, x, r, g, b)
    if name == "remove" or focus in (4, 5):
        assert np.ptp(image[275*scale:292*scale, 142*scale:218*scale], axis=(0, 1)).max() < 4, name
    return image


def record(path, theme):
    data = read(path/"events.json")
    assert data["scale"] == 2 and data["dark"] == (theme == "dark")
    assert not any(data[k] for k in ("reduceMotion", "increaseContrast", "reduceTransparency"))
    assert [e["name"] for e in data["events"]] == list(FOCUS)
    images = {}
    for (name, state), event in zip(expected(FOCUS), data["events"]):
        assert event["key"] and all(event[k] == v for k, v in state.items()), (path, name, event)
        if path.name == "swiftui":
            for key, visible in (("frame", state["open"]), ("childFrame", state["reviewing"])):
                assert event.get(key) == ([36, 92, 288, 156] if visible else None), event
        images[name] = pixels(path, name, data["dark"], 2)
    return data["os"], images


def panel(image):
    mid = len(image)//2
    return image[mid-156:mid+156, 72:648]


def compare(path):
    (os, a), (other, b) = [record(path/app, path.name) for app in ("swiftui", "gpui")]
    assert os == other
    errors = {}
    for name, focus in FOCUS.items():
        if focus in (2, 3):
            errors[name] = round(float(abs(panel(a[name])-panel(b[name])).mean()), 3)
            assert errors[name] < 7, (path, name, errors[name])
            assert abs(a[name][120, 360]-b[name][120, 360]).max() < 4, (name, "backdrop")
    for images in (a, b):
        for name in ("back", "apply"):
            assert abs(panel(images[name])-panel(images["review"])).mean() < 1, name
        assert abs(panel(images["child"])-panel(images["parent"])).mean() > 1
    board = Image.new("RGB", (1280, 1000), "#faf9f6")
    pen = ImageDraw.Draw(board)
    font = ImageFont.load_default(size=30)
    for col, (label, images) in enumerate((("SwiftUI", a), ("GPUI", b))):
        x = col*640
        pen.text((x+320, 36), label, anchor="mm", font=font, fill="#202321")
        for row, name in enumerate(("child", "back")):
            image = images[name]
            mid = len(image)//2
            board.paste(Image.fromarray(image[mid-185:mid+185, 44:676].astype("uint8")), (x+4, 72+row*378))
        board.paste(Image.fromarray(images["fallback"][488:648, 44:676].astype("uint8")), (x+4, 828))
    board.save(path.with_suffix(".png"))
    return dict(os=os, checkpoints=len(FOCUS), focus=FOCUS, panel_mae=errors,
                fallback="Layers", after_tab="Places", counts=list(expected(FOCUS))[-1][1])


def linux(root, theme):
    results = {}
    for scale in (1, 2):
        captures = []
        for backend in ("x11", "wayland"):
            path = root/f"{backend}-{scale}"
            images = []
            receipts = results[path.name] = {}
            for name, state in expected(LINUX):
                receipt = receipts[name] = read(path/(name+".json"))
                status = "Reset {applied} / Back {declined} / Close {cancelled} / Places {places} / Layers {layers}"
                dialog = "Reset map?" if state["reviewing"] else "Reset view?" if state["open"] else None
                assert receipt == dict(dialog=dialog, status=status.format(**state),
                                       removed=name == "remove" or FOCUS[name] in (4, 5)), (path, name, receipt)
                images.append(pixels(path, name, theme == "dark", scale))
            captures.append(images)
        assert np.array_equal(*captures), ("Compositor pixels differ", scale)
    return dict(appearance=theme, checkpoints=len(LINUX), receipts=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--linux", choices=("light", "dark"))
    args = parser.parse_args()
    result = linux(args.root, args.linux) if args.linux else {
        theme: compare(args.root/theme) for theme in ("light", "dark")}
    (args.root/"results.json").write_text(json.dumps(result, indent=2)+"\n")
    print("Nested sheet checks passed", args.root)
