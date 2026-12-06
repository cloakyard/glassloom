#!/usr/bin/env python3
"""Grade the visible control, keyboard focus, ring and actions during availability changes."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from button_frames import STOPS, frames, read, ring

SUFFIXES = ("-setup", "-route", "", "-space", "-click", "-tab", "-tab-space",
            "-back", "-restore", "-next", "-next-space")
PHASES = ["open"] + [case+suffix for case in ("disable", "remove") for suffix in SUFFIXES]


def state(frame, scale):
    # The center of Route contains the label. Sample teal above the pointer
    # parked between Route and Soundings, clear of either ring.
    label = frame[165*scale:175*scale, 76*scale:104*scale].astype(int)
    contrast = abs(label-frame[60*scale, 180*scale]).max()
    if contrast < 5:
        return "removed"
    if contrast < 110:
        return "disabled"
    return "enabled"


def record(path, theme, navigation, linux=False):
    data = read(path)
    scale = data["scale"]
    if linux:
        assert path.name == f"{data['backend']}-{scale}"
    else:
        assert scale == 2 and data["dark"] == (theme == "dark")
        assert data["keyboardNavigation"] == navigation
        assert not any(data[k] for k in ("increaseContrast", "reduceMotion", "reduceTransparency"))
    assert [p["name"] for p in data["phases"]] == PHASES
    images = frames(path, PHASES)
    steps, count = {}, 0
    for phase in data["phases"]:
        name = phase["name"]
        frame = images[name]
        assert frame.shape[1] == 360*scale and frame.shape[0] in (340*scale, 341*scale)
        text = frame[165*scale:175*scale, 255*scale:285*scale]
        assert (text.min() < 15 if theme == "light" else text.max() > 235), (path, name)
        delta = phase["actions"]-count
        count = phase["actions"]
        assert delta == 0 or delta in [1 << i for i in range(10)], (path, phase)
        focus = phase["focused"] if linux else ([] if phase["focus"] == -1 else [phase["focus"]])
        assert all(0 <= i < len(STOPS) for i in focus), (path, phase)
        steps[name] = dict(state=state(frame, scale), focus=[STOPS[i] for i in focus],
                           ring=[STOPS[i] for i in ring(frame, scale)],
                           action=STOPS[delta.bit_length()-1] if delta else None)
    return steps, images


def expected(navigation, swift=False):
    # Separate expectations for the native observation and the disabled-action policy.
    phases = {}
    for name in PHASES:
        case, _, step = name.partition("-")
        kind, i = "enabled", 0
        if step in ("setup", "route"):
            i = 5 if step == "setup" else 4
        elif case != "open":
            if step not in ("restore", "next", "next-space"):
                kind = "disabled" if case == "disable" else "removed"
            if step in ("", "space", "click"):
                i = 4 if case == "disable" else 5
            elif step in ("back", "restore"):
                i = 9 if case == "disable" else 5
            else:  # Tab and Space before and after reinsertion
                i = 0 if case == "disable" else 6
        focus = [STOPS[i]] if navigation else []
        fires = navigation and name.endswith("-space") and (swift or name != "disable-space")
        phases[name] = dict(state=kind, focus=focus, ring=focus, action=STOPS[i] if fires else None)
    return phases


def compare(steps, want, path, previous=False):
    failures = [name for name in PHASES if steps[name] != want[name]]
    assert previous or not failures, (path, [(n, steps[n], want[n]) for n in failures])
    return failures


def linux_run(root, theme):
    results, enabled_mismatches = {}, {}
    want = expected(True)
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            path = root/f"{backend}-{scale}"
            steps, _ = record(path, theme, True, linux=True)
            compare(steps, want, path)
            enabled_mismatches[path.name] = []
            for phase in read(path)["phases"]:
                kind = steps[phase["name"]]["state"]
                assert phase["buttons"] == (9 if kind == "removed" else 10)
                assert ("click" in phase.get("route_actions", [])) == (kind == "enabled"), phase
                if kind != "removed" and phase["route_enabled"] != (kind == "enabled"):
                    enabled_mismatches[path.name].append(phase["name"])
            results[path.name] = len(steps)
    return dict(appearance=theme, checks=results, phases=steps, matched=sum(results.values()),
                atspi_enabled_mismatches=enabled_mismatches)


def mac_run(root, theme, navigation):
    native, actual, old = [root/theme/app for app in ("swiftui", "gpui", "previous")]
    os = read(native)["os"]
    assert read(actual)["os"] == os
    a, swift = record(native, theme, navigation)
    b, gpui = record(actual, theme, navigation)
    compare(a, expected(navigation, swift=True), native)
    compare(b, expected(navigation), actual)
    diffs = {n: dict(swiftui=a[n], gpui=b[n]) for n in PHASES if a[n] != b[n]}
    result = dict(os=os, keyboard_navigation=navigation, matched=len(a)-len(diffs),
                  differences=diffs, gpui=b)
    if (old/"focus.json").exists():
        assert read(old)["os"] == os
        previous, _ = record(old, theme, navigation)
        failed = compare(previous, a, old, previous=True)
        result.update(previous_matches=len(a)-len(failed), previous_mismatches=failed)
    return result, (swift, gpui)


def board(path, pairs):
    # Keep the original 2× face pixels. Omit the empty space between columns.
    page = Image.new("RGB", (800, 752), "#faf9f6")
    pen = ImageDraw.Draw(page)
    font = ImageFont.load_default(size=24)
    for x, title in ((198, "SwiftUI"), (602, "GPUI")):
        pen.text((x, 25), title, anchor="mm", font=font, fill="#202321")
    for row, (mode, name, label) in enumerate((
            ("on", "disable-route", "Route has keyboard focus"),
            ("on", "disable", "Disabled · the ring stays on Route"),
            ("on", "disable-space", "Space · SwiftUI fires Route, GPUI blocks it"),
            ("on", "remove", "Removed · focus moves to Soundings"),
            ("on", "remove-restore", "Restored · Soundings keeps focus"))):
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
    print("Button availability checks passed", args.root)
