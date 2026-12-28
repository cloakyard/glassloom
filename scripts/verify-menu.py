#!/usr/bin/env python3
"""Grade the Layers menu from actual window pixels, focus and action receipts."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

STOPS = """rest opened first skip last boundary up return reopen hover selected
disabled-open disabled-hover disabled-click cancel outside-open outside focus
space escape again again-down again-return hold drag release second-hold leave drop-outside finish""".split()
OPEN = set("""opened first skip last boundary up reopen hover disabled-open disabled-hover
disabled-click outside-open space again again-down hold drag second-hold leave drop-outside""".split())
ROWS = dict(first=122, skip=170, last=205, boundary=205, up=170, hover=170,
            hold=122, drag=205, **{"again-down": 122, "second-hold": 122})
COMMANDS = {"return": 3, "selected": 3, "again-return": 1, "release": 4}


def read(path):
    return json.loads(path.read_text())


def frame(path, name):
    with Image.open(path/(name+".png")) as image:
        return np.asarray(image.convert("RGB"), dtype=np.int16)


def linux(root, theme):
    receipts = {}
    original = root.resolve() == Path(__file__).resolve().parents[1]/"evidence/interaction/menu/linux"/theme
    for scale in (1, 2):
        captures = []
        for backend in ("x11", "wayland"):
            path = root/f"{backend}-{scale}"
            opened = read(path/"open.json")
            assert opened["labels"] == ["Depth contours", "Currents", "Soundings", "Reset view"]
            assert opened["roles"] == ["menu item"]*4 and opened["status"] == "None / 0"
            assert opened["actions"] == [["click"], [], ["click"], ["click"]]
            if not original:
                assert opened["enabled"] == opened["sensitive"] == [True, False, True, True], path
            selected = read(path/"select.json")
            assert selected == {"closed": True, "status": "Soundings / 1"}
            frames = [frame(path, n) for n in ("rest", "opened", "selected")]
            assert all(im.shape == (340*scale, 360*scale, 3) for im in frames)
            area = np.s_[110*scale:216*scale, 136*scale:256*scale]
            rest, panel, closed = [im[area] for im in frames]
            assert np.array_equal(rest, closed) and np.max(abs(panel-rest)) > 70
            assert (panel[60*scale, 100*scale, 1] > 165) == (theme == "light")
            captures.append(frames)
            receipts[path.name] = dict(opened=opened, selected=selected)
            for name, previous in (("rest", None), ("opened", rest), ("selected", panel)):
                if (path/f"{name}-first.png").exists():
                    first = frame(path, name+"-first")[area]
                    assert not first.any() or np.array_equal(first, previous), (path, name, "unexpected early pixels")
                    receipts[path.name].setdefault("early", {})[name] = "previous" if first.any() else "black"
        assert np.array_equal(*captures), ("Compositor pixels differ", scale)
    return dict(appearance=theme, receipts=receipts)


def recording(path, theme):
    data = read(path/"events.json")
    assert data["key"] and data["scale"] == 2 and data["dark"] == (theme == "dark")
    assert not any(data[k] for k in ("reduceMotion", "increaseContrast", "reduceTransparency"))
    assert [e["name"] for e in data["events"]] == STOPS
    assert data["events"][0]["focused"], "Enable Keyboard Navigation before recording"
    frames = {}
    count = selection = 0
    for event in data["events"]:
        name = event["name"]
        if name in COMMANDS:
            count += 1
            selection = COMMANDS[name]
        assert (event["actions"], event["selection"]) == (count, selection), (path, event)
        # The GPUI host is one point taller at the bottom. Both use a top-left origin.
        image = frames[name] = frame(path, name)[:680]
        assert image.shape == (680, 720, 3)
        r, g, b = image[180, 268]
        assert event["focused"] and b-r > 80 and b-g > 28, (path, name, "focus")
        diff = abs(image-frames["rest"])[220:440, 275:500]
        assert (np.sum(diff.max(2) > 45) > 1000) == (name in OPEN), (path, name, "panel")
        r, g, b = image[215:450].transpose(2, 0, 1)
        y, x = np.where((b > 228) & (g < 146) & (r < 80))
        if name in ROWS:
            center = ROWS[name]*2
            assert len(x) > 9000, (path, name)
            bounds = (x.min(), y.min()+215, x.max()+1, y.max()+216)
            assert bounds == (272, center-24, 504, center+24), (path, name, bounds)
        else:
            assert not len(x), (path, name, "unexpected highlight")
    return data["os"], frames


def sheet(path, pair):
    image = Image.new("RGB", (960, 784), "#faf9f6")
    pen = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=24)
    for j, (app, frames) in enumerate(zip(("SwiftUI", "GPUI"), pair)):
        for i, (name, label) in enumerate([("opened", "Open"), ("skip", "Arrow down"), ("drag", "Drag")]):
            x, y = i*320, j*392
            pen.text((x+160, y+24), f"{app}  /  {label}", anchor="mm", font=font, fill="#202321")
            image.paste(Image.fromarray(frames[name][132:470, 232:542].astype("uint8")), (x+5, y+47))
    image.save(path.with_suffix(".png"))


def compare(path, *, save_sheet=True):
    (os, native), (other, gpui) = [recording(path/app, path.name) for app in ("swiftui", "gpui")]
    assert os == other
    if save_sheet:
        sheet(path, (native, gpui))
    error = {name: abs(gpui[name]-native[name]) for name in STOPS}
    panel = {n: round(float(error[n][210:444, 262:514].mean()), 3) for n in STOPS if n in OPEN}
    trigger = float(error["rest"][146:210, 256:464].mean())
    assert max(panel.values()) < 13 and trigger < 9, (path, panel, trigger)
    return dict(os=os, stops=len(STOPS), actions=len(COMMANDS), highlight_centers_pt=ROWS,
                trigger_mae=round(trigger, 3), panel_mae=round(float(np.mean(list(panel.values()))), 3),
                panel_by_stop=panel)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--linux", choices=("light", "dark"))
    parser.add_argument("--check-recorded", action="store_true",
                        help="compare with results.json without overwriting the report or images")
    args = parser.parse_args()
    result = linux(args.root, args.linux) if args.linux else {
        t: compare(args.root/t, save_sheet=not args.check_recorded) for t in ("light", "dark")}
    report = args.root/"results.json"
    if args.check_recorded:
        assert result == read(report), f"stale menu comparison: {report}"
    else:
        report.write_text(json.dumps(result, indent=2)+"\n")
    print("Menu checks passed", args.root)
