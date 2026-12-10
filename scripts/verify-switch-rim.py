#!/usr/bin/env python3
"""Score dark switch reflections against the same 2× SwiftUI crops on Mac and Linux."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

from switch_recording import Recording, edge_error, rim

HERE = Path(__file__).parent
APPS = ("swiftui", "previous", "gpui")


def extract(root, before, after):
    # The ordinary switch replay ends on a plum background reserved for this check.
    fixture = runpy.run_path(str(HERE/"verify-switch.py"))
    for theme in ("light", "dark"):
        out = root/"plum"/theme
        out.mkdir(exist_ok=True, parents=True)
        versions = set()
        for app in APPS:
            base = before if app == "previous" else after
            folder = base/theme/("swiftui" if app == "swiftui" else "gpui")
            run = fixture["Run"](folder, theme)
            versions.add(run.os)
            Image.fromarray(run.stops["alternate-press"]).save(out/(app+".png"))
        assert len(versions) == 1


def window(folder, scale, right):
    with Image.open(folder/("right-3.png" if right else "left-3.png")) as image:
        assert image.size == (360*scale, 200*scale)
        return np.asarray(image.convert("RGB"))[74*scale:126*scale, 140*scale:220*scale]


def compare(root):
    phases = runpy.run_path(str(HERE/"verify-switch-braking.py"))["PHASES"]
    result = {}
    for theme in ("light", "dark"):
        mac = {app: Recording(root/"paired"/theme/app, theme, phases) for app in APPS}
        plum = {}
        for app in APPS:
            with Image.open(root/"plum"/theme/(app+".png")) as image:
                assert image.size == (160, 104)
                frame = np.asarray(image.convert("RGB"))
                assert frame[0, 0, 0] > frame[0, 0, 1] and abs(rim(frame)[0]+9) <= .75
                plum[app] = frame
        scores = {"plum": {app: edge_error(plum["swiftui"], plum[app], False) for app in APPS[1:]}}
        for side, right in (("left", False), ("right", True)):
            frames = {app: run.at("across", 700) if right else run.at("lift", 395) for app, run in mac.items()}
            scores[side] = {"mac": {app: edge_error(frames["swiftui"], frames[app], right) for app in APPS[1:]}}
            for backend in ("x11", "wayland"):
                for scale in (1, 2):
                    name = f"{backend}-{scale}"
                    before, after = [window(base/"linux"/theme/name, scale, right)
                                     for base in (root.parent/"travel", root)]
                    # The extra stroke must leave the darkest horizontal landmarks alone.
                    band = slice(25*scale, 27*scale)
                    assert np.array_equal(before[band], after[band]), (theme, side, name)
                    changed = int(np.count_nonzero(np.any(before != after, axis=2)))
                    assert (changed > 0) == (theme == "dark")
                    row = {"changed_pixels": changed}
                    if scale == 2:
                        row["previous"] = edge_error(frames["swiftui"], before, right)
                        row["gpui"] = edge_error(frames["swiftui"], after, right)
                    scores[side][name] = row
        if theme == "dark":
            comparisons = [scores["plum"]] + [scores[side][host] for side in ("left", "right")
                                               for host in ("mac", "x11-2", "wayland-2")]
            for row in comparisons:
                before, after = row["previous"], row["gpui"]
                assert after["reflection"] < before["reflection"] and after["crop"] < before["crop"]
                assert abs(after["interior"] - before["interior"]) < .1
        result[theme] = scores
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--plum", nargs=2, type=Path, metavar=("BEFORE", "AFTER"))
    mode.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    if args.plum:
        extract(args.root, *args.plum)
    report = compare(args.root)
    path = args.root/"rim.json"
    if args.check_recorded:
        assert report == json.loads(path.read_text()), path
    else:
        path.write_text(json.dumps(report, indent=2)+"\n")
    print("Verified paired switch rims, plum holds and both Linux scales")
