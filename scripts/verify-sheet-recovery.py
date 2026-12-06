#!/usr/bin/env python3
"""Check focus and action routing when the opener and its successor disappear."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from sheet_pixels import check, frame, read

# The first four Tabs establish the actual order before either button disappears.
STEPS = dict(rest=1, layers=4, route=6, places=5, opener=1, open=2, remove=2,
             fallback=6, activate=6, next=5, other=5, wrap=6)
HOST = {5: ("Places", 41), 1: ("Map options", 139), 4: ("Layers", 236), 6: ("Route", 318)}


def states(previous=False):
    removed = False
    counts = dict(places=0, layers=0, route=0, opens=0, cancelled=0, reviews=0, declined=0, applied=0)
    for name, focus in STEPS.items():
        removed |= name == "remove"
        if previous and removed and focus in (5, 6):
            focus = 5 if focus == 6 else 6
        counts["opens"] += name == "open"
        counts["cancelled"] += name == "fallback"
        if name in ("activate", "other"):
            counts[HOST[focus][0].lower()] += 1
        yield name, removed, dict(**counts, focus=focus, open=focus == 2, reviewing=False)


def pixels(path, name, removed, focus, dark, scale):
    image = frame(path, name)
    assert image.shape[:2] in ((340*scale, 360*scale), (341*scale, 360*scale))
    if focus == 2:
        check(image, focus, dark, scale, (path, name))
    else:
        assert np.ptp(image[85*scale:255*scale], axis=(0, 1)).max() < 4, (path, name)
    for code, (label, x) in HOST.items():
        patch = image[275*scale:293*scale, (x-24)*scale:(x+24)*scale]
        blank = np.ptp(patch, axis=(0, 1)).max() < 4
        assert blank == (removed and code in (1, 4)), (path, name, label, "visibility")
        if focus != 2:
            r, g, b = image[269*scale, x*scale]
            assert (b-r > 100 and b-g > 35) == (code == focus), (path, name, label, "ring")
    return image


def record(path, theme, previous=False):
    data = read(path/"events.json")
    assert data["scale"] == 2 and data["dark"] == (theme == "dark")
    assert not any(data[k] for k in ("reduceMotion", "increaseContrast", "reduceTransparency"))
    assert [e["name"] for e in data["events"]] == list(STEPS)
    images = {}
    for (name, removed, expected), event in zip(states(previous), data["events"]):
        assert event["key"] and all(event[k] == v for k, v in expected.items()), (path, name, event)
        if path.name == "swiftui":
            assert event.get("frame") == ([36, 92, 288, 156] if expected["open"] else None)
        images[name] = pixels(path, name, removed, event["focus"], data["dark"], 2)
    return data["os"], images, {e["name"]: e["focus"] for e in data["events"]}


def compare(root, theme):
    os, native, focus = record(root/theme/"swiftui", theme)
    other, gpui, actual = record(root/theme/"gpui", theme)
    assert os == other and focus == actual
    result = dict(os=os, checkpoints=len(focus), focus=actual, fallback=HOST[actual["fallback"]][0],
                  after_tab=HOST[actual["next"]][0])
    rows = [("Original order  /  SwiftUI", native["rest"]), ("After Escape  /  SwiftUI", native["fallback"])]
    old = root/"baseline"/theme/"gpui"
    if (old/"events.json").exists():
        before, baseline, prior = record(old, theme, previous=True)
        assert before == os
        result["previous"] = dict(fallback=HOST[prior["fallback"]][0], focus=prior)
        rows.append(("After Escape  /  GPUI before", baseline["fallback"]))
    rows.extend([("After Escape  /  GPUI now", gpui["fallback"]), ("After Tab  /  GPUI now", gpui["next"])])
    board = Image.new("RGB", (720, 168*len(rows)), "#faf9f6")
    pen = ImageDraw.Draw(board)
    font = ImageFont.load_default(size=26)
    for i, (label, image) in enumerate(rows):
        y = i*168
        pen.text((360, y+28), label, anchor="mm", font=font, fill="#202321")
        board.paste(Image.fromarray(image[512:624].astype("uint8")), (0, y+56))
    board.save(root/(theme+".png"))
    return result


def linux(root, theme):
    results = {}
    for scale in (1, 2):
        captures = []
        for backend in ("x11", "wayland"):
            path = root/f"{backend}-{scale}"
            images = []
            receipts = results[path.name] = {}
            for name, removed, state in states():
                receipt = receipts[name] = read(path/(name+".json"))
                buttons = [label for k, (label, _) in HOST.items() if not removed or k in (5, 6)]
                status = ("Reset {applied} / Back {declined} / Close {cancelled} / "
                          "Places {places} / Layers {layers} / Route {route}").format(**state)
                assert receipt == dict(open=state["open"], buttons=buttons, status=status), (path, name, receipt)
                images.append(pixels(path, name, removed, state["focus"], theme == "dark", scale))
            captures.append(images)
        assert np.array_equal(*captures), ("Compositor pixels differ", scale)
    return dict(appearance=theme, checkpoints=len(STEPS), receipts=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--linux", choices=("light", "dark"))
    args = parser.parse_args()
    result = linux(args.root, args.linux) if args.linux else {
        theme: compare(args.root, theme) for theme in ("light", "dark")}
    (args.root/"results.json").write_text(json.dumps(result, indent=2)+"\n")
    print("Sheet recovery checks passed", args.root)
