#!/usr/bin/env python3
"""Check focus, visible rings and the recipient of each action independently."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from button_frames import STOPS, frames, read, ring

PHASES = """open initial-space initial-tab request-route hold-soundings click-soundings
space-down space-up tab tab-space back-tab hold-route outside cancel cancel-space
background background-space return""".split()
LINUX = [p.replace("request-route", "route").replace("space-down", "space")
         for p in PHASES if p != "space-up"]


def expected(phase, navigation):
    # Indices in row-major order. Click and Space deliberately name different
    # recipients. A release, Return or cancelled drag must never fire again.
    focus = {"open": 0, "initial-space": 0, "initial-tab": 1, "tab": 5, "tab-space": 5}.get(phase, 4)
    action = {"initial-space": 0, "space-down": 4, "space": 4, "tab-space": 5,
              "cancel-space": 4, "background-space": 4}.get(phase)
    if not navigation:
        focus, action = None, None
    if phase == "click-soundings":
        action = 5
    return focus, action


def check(path, theme, navigation, linux=False, previous=False):
    data = read(path)
    scale = data["scale"]
    names = LINUX if linux else PHASES
    assert [p["name"] for p in data["phases"]] == names
    if linux:
        assert path.name == f"{data['backend']}-{scale}"
    else:
        assert data["keyboardNavigation"] == navigation and data["dark"] == (theme == "dark")
        assert scale == 2 and not any(data[k] for k in ("increaseContrast", "reduceMotion", "reduceTransparency"))
    images = frames(path, names)
    steps, failed = {}, []
    count = 0
    for phase in data["phases"]:
        name = phase["name"]
        frame = images[name]
        assert frame.shape[1] == 360*scale and frame.shape[0] in (340*scale, 341*scale)
        text = frame[165*scale:175*scale, 80*scale:100*scale]
        assert (text.min() < 15 if theme == "light" else text.max() > 235), (path, name)
        rings = ring(frame, scale)
        delta = phase["actions"]-count
        count = phase["actions"]
        assert delta == 0 or delta in [1 << i for i in range(10)], (path, phase)
        action = delta.bit_length()-1 if delta else None
        target, fired = expected(name, navigation)
        want = [] if target is None else [target]
        focus = phase["focused"] if linux else ([] if phase["focus"] == -1 else [phase["focus"]])
        steps[name] = dict(focus=[STOPS[i] for i in focus], ring=[STOPS[i] for i in rings],
                           action=None if action is None else STOPS[action])
        if focus != want or rings != want or action != fired:
            failed.append(name)
    assert previous or not failed, (path, [(n, steps[n]) for n in failed])
    return steps, failed, images


def linux_run(root, theme):
    results = {}
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            path = root/f"{backend}-{scale}"
            steps, _, _ = check(path, theme, True, linux=True)
            if results:
                assert steps == first
            else:
                first = steps
            results[path.name] = len(steps)
    return dict(appearance=theme, checks=results, phases=first, matched=sum(results.values()))


def mac_run(root, theme, navigation):
    native, actual, old = [root/theme/app for app in ("swiftui", "gpui", "previous")]
    os = read(native)["os"]
    assert read(actual)["os"] == os
    a, _, swift = check(native, theme, navigation)
    b, _, gpui = check(actual, theme, navigation)
    assert a == b
    result = dict(os=os, keyboard_navigation=navigation, matched=len(a), phases=a)
    if (old/"focus.json").exists():
        assert read(old)["os"] == os
        _, failed, _ = check(old, theme, navigation, previous=True)
        result.update(previous_matches=len(a)-len(failed), previous_mismatches=failed)
        assert failed
    return result, (swift, gpui)


def board(path, pairs):
    # Keep the original 2× face pixels. Omit the empty space between columns.
    page = Image.new("RGB", (800, 752), "#faf9f6")
    pen = ImageDraw.Draw(page)
    font = ImageFont.load_default(size=24)
    for x, title in ((198, "SwiftUI"), (602, "GPUI")):
        pen.text((x, 25), title, anchor="mm", font=font, fill="#202321")
    for row, (mode, name, label) in enumerate((
            ("on", "hold-soundings", "Hold Soundings · Route keeps focus"),
            ("on", "space-up", "After the click, Space activates Route"),
            ("on", "tab-space", "Tab, then Space activates Soundings"),
            ("on", "back-tab", "Shift-Tab returns to Route"),
            ("off", "space-up", "Navigation off · Space does nothing"))):
        y = 48 + row*140
        pen.text((400, y+23), label, anchor="mm", font=font, fill="#202321")
        for col, images in enumerate(pairs[mode]):
            frame = images[name][294:386]
            strip = np.concatenate([frame[:, 94:266], frame[:, 428:652]], axis=1)
            page.paste(Image.fromarray(strip), (404*col, y+46))
    page.save(path)


def verify(root, paired):
    result = {}
    for theme in ("light", "dark"):
        if paired:
            modes, pairs = {}, {}
            for mode in ("off", "on"):
                modes[mode], pairs[mode] = mac_run(root/mode, theme, mode == "on")
            assert modes["off"]["os"] == modes["on"]["os"]
            result[theme] = modes
            board(root/(theme+".png"), pairs)
        else:
            enabled = read(root/theme/"swiftui")["keyboardNavigation"]
            result[theme], _ = mac_run(root, theme, enabled)
    if not paired:
        assert result["light"]["keyboard_navigation"] == result["dark"]["keyboard_navigation"]
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--paired", action="store_true")
    mode.add_argument("--linux", choices=("light", "dark"))
    args = parser.parse_args()
    results = linux_run(args.root, args.linux) if args.linux else verify(args.root, args.paired)
    (args.root/"results.json").write_text(json.dumps(results, indent=2)+"\n")
    print("Button focus checks passed", args.root)
