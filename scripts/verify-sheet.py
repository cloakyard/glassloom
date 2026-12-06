#!/usr/bin/env python3
"""Check confirmation sheets from the saved input sequence and actual window pixels."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

# 1 = opener, 2 = Cancel, 3 = Reset
FOCUS = {"rest": 1, "open": 2, "tab": 3, "wrap": 2, "back": 3, "outside": 3,
         "escape": 1, "reopen": 2, "return": 1, "glass": 2, "cancel": 1,
         "again": 2, "reset": 1, "space-open": 2, "space-cancel": 1,
         "space-again": 2, "space-tab": 3, "space-reset": 1}
OPEN = {"open", "reopen", "glass", "again", "space-open", "space-again"}
CANCEL = {"escape", "cancel", "space-cancel"}
CONFIRM = {"return", "reset", "space-reset"}


def read(path):
    return json.loads(path.read_text())


def frame(path, name):
    with Image.open(path/(name+".png")) as image:
        return np.asarray(image.convert("RGB"), dtype=np.int16)


def check(image, focus, dark, scale, stamp):
    h, w = image.shape[:2]
    assert w == 360*scale and h in (340*scale, 341*scale), stamp
    y = h//2 - 78*scale
    background = image[48*scale, 16*scale]
    if focus == 1:
        assert np.max(abs(image[100*scale:240*scale]-background)) < 4, stamp
        r, g, b = image[269*scale, w//2]
        assert b-r > 100 and b-g > 35, (stamp, "opener ring")
        return
    # Measure the cross-section through the center, away from rounded corners.
    def extent(line, offset):
        points = np.flatnonzero(abs(line-background).max(1) > 10) + offset
        return (points[0], points[-1]+1) if len(points) else None

    assert extent(image[h//2, 12*scale:-12*scale], 12*scale) == (36*scale, 324*scale), stamp
    assert extent(image[60*scale:260*scale, w//2], 60*scale) == (y, y+156*scale), stamp
    assert (image[h//2, 245*scale, 1] < 128) == dark, stamp
    for choice, x in ((2, 198), (3, 273)):
        r, g, b = image[y+108*scale:y+110*scale, (x-10)*scale:(x+10)*scale].mean((0, 1))
        assert (b-r > 60) == (choice == focus), (stamp, "focus ring", choice, r, g, b)
    return image[y:y+156*scale, 36*scale:324*scale]


def linux(root, theme):
    results = {}
    for scale in (1, 2):
        captures = []
        for backend in ("x11", "wayland"):
            path = root/f"{backend}-{scale}"
            frames, receipts = [], {}
            for name in ("open", "tab", "wrap", "escape", "reopen", "reset"):
                event = receipts[name] = read(path/(name+".json"))
                opened = FOCUS[name] != 1
                cancelled = int(name in ("escape", "reopen", "reset"))
                assert event == dict(open=opened, dialog="Reset view?" if opened else None,
                                     status=f"Reset {int(name == 'reset')} / Cancel {cancelled}"), (path, event)
                image = frame(path, name)
                check(image, FOCUS[name], theme == "dark", scale, (path, name))
                frames.append(image)
            captures.append(frames)
            results[path.name] = receipts
        assert np.array_equal(*captures), ("Compositor pixels differ", scale)
    return dict(appearance=theme, receipts=results)


def recording(path, theme):
    data = read(path/"events.json")
    assert data["scale"] == 2 and data["dark"] == (theme == "dark")
    assert not any(data[k] for k in ("reduceMotion", "increaseContrast", "reduceTransparency"))
    assert [e["name"] for e in data["events"]] == list(FOCUS)
    assert data["events"][0]["focus"] == 1, "Record with Keyboard Navigation enabled"
    frames = {}
    opens = applied = cancelled = 0
    for e in data["events"]:
        name = e["name"]
        opens += name in OPEN
        applied += name in CONFIRM
        cancelled += name in CANCEL
        assert e["key"] and e["focus"] == FOCUS[name], (path, e)
        assert e["open"] == (opens > applied+cancelled), (path, e)
        assert (e["opens"], e["applied"], e["cancelled"]) == (opens, applied, cancelled), (path, e)
        if path.name == "swiftui":
            assert e.get("frame") == ([36, 92, 288, 156] if e["open"] else None), e
        image = frame(path, name)
        panel = check(image, e["focus"], theme == "dark", 2, (path, name))
        if panel is not None:
            frames[name] = (image, panel)
    return data["os"], frames


def compare(path):
    (os, a), (other, b) = [recording(path/app, path.name) for app in ("swiftui", "gpui")]
    assert os == other
    errors, scrim = {}, []
    for name in a:
        errors[name] = round(float(abs(a[name][1]-b[name][1]).mean()), 3)
        scrim.append(abs(a[name][0][100:160, 100:620]-b[name][0][100:160, 100:620]).mean())
    assert max(errors.values()) < 7 and max(scrim) < 3, (path, errors, scrim)
    sheet = Image.new("RGB", (1280, 864), "#faf9f6")
    pen = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=28)
    for i, (label, frames) in enumerate((("SwiftUI", a), ("GPUI", b))):
        for j, (name, state) in enumerate((("open", "Standard"), ("glass", "Regular glass"))):
            x, y = i*640, j*432
            pen.text((x+320, y+30), f"{label}  /  {state}", anchor="mm", font=font, fill="#202321")
            image = frames[name][0]
            mid = image.shape[0]//2
            crop = image[mid-182:mid+182, 44:676]
            sheet.paste(Image.fromarray(crop.astype("uint8")), (x+4, y+60))
    sheet.save(path.with_suffix(".png"))
    return dict(os=os, stops=len(FOCUS), presentations=len(OPEN), confirmed=len(CONFIRM),
                cancelled=len(CANCEL), focus=FOCUS, panel_size_pt=[288, 156],
                panel_mae=errors, backdrop_mae=round(float(np.mean(scrim)), 3))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--linux", choices=("light", "dark"))
    args = parser.parse_args()
    result = linux(args.root, args.linux) if args.linux else {
        theme: compare(args.root/theme) for theme in ("light", "dark")}
    (args.root/"results.json").write_text(json.dumps(result, indent=2)+"\n")
    print("Sheet checks passed", args.root)
