#!/usr/bin/env python3
"""Read the focus ring around the navigation link and Back, independently of the OS focus reports."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np

replay = runpy.run_path(str(Path(__file__).with_name("verify-windows-navigation.py")))
navigation = replay["study"]
ROOT = navigation["REFERENCE"]
CHECKS = ("root", "focused-open", "opened-space", "focused-back", "back-space", "reopen",
          "focused-photo", "photo-space")
# Both rectangles exclude the colored destination card, sidebar and tabs.
TARGETS = {"link": (230, 218, 390, 266), "back": (118, 341, 278, 389)}


def ring(image, scale, rect):
    left, top, right, bottom = rect
    r, g, b = image[top*scale:bottom*scale, left*scale:right*scale].transpose(2, 0, 1)
    mask = (b-r > 40) & (b-g > 15)
    if not np.any(mask):
        return None
    edges = navigation["bounds"](mask, scale, left, top)
    assert (edges[2]-edges[0]) >= 40 and 27 <= edges[3]-edges[1] <= 37, edges
    return edges


def compare(folder, reference, theme):
    data = {}
    for platform, path, scale in (("windows", folder, 1), ("swiftui", reference, 2)):
        if platform == "windows":
            rows = replay["observations"](path, replay["focus_states"](True))
        else:
            rows = {name: json.loads((path/(name+".json")).read_text()) for name in CHECKS}
        result = {}
        for name in CHECKS:
            image = navigation["read"](path/(name+".png"), scale)
            focus = rows[name]["focused"]
            assert focus is not None, (name, platform)
            target = {"Open album": "link", "View photo": "link", "Back": "back"}.get(focus["name"])
            rings = {key: ring(image, scale, rect) for key, rect in TARGETS.items()}
            assert [key for key, edges in rings.items() if edges] == ([target] if target else []), (name, platform, focus, rings)
            result[name] = dict(focus=[focus["role"], focus["name"]], rings_pt=rings)
        data[platform] = result
    keyboard = json.loads((reference/"conditions.json").read_text())["keyboardNavigation"]
    both = []
    for name in CHECKS:
        for key in TARGETS:
            a, b = (data[platform][name]["rings_pt"][key] for platform in ("swiftui", "windows"))
            if a and b:
                both.append(dict(step=name, target=key, edge_error_pt=navigation["error"](a, b)))
    return dict(theme=theme, swiftui_keyboard_navigation=keyboard, **data, shared_rings=both)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("theme", choices=("light", "dark"))
    parser.add_argument("--windows", type=Path, help="directory containing Windows focus frames")
    parser.add_argument("--swiftui", type=Path, help="directory containing native focus frames")
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    windows = args.windows or ROOT/"windows"/args.theme/"focus"
    reference = args.swiftui or ROOT/"focus/keyboard-off"/args.theme/"swiftui"
    report = compare(windows, reference, args.theme)
    filename = "rings-keyboard-on.json" if report["swiftui_keyboard_navigation"] else "rings-keyboard-off.json"
    if args.check_recorded:
        assert json.loads((windows/filename).read_text()) == report, windows
    else:
        (windows/filename).write_text(json.dumps(report, indent=2)+"\n")
    print("Navigation focus rings", args.theme, len(CHECKS), "states per platform", report["shared_rings"])
