"""Check interrupted pointer sequences, including the first independent click afterward."""
import argparse
import json
from pathlib import Path

import numpy as np

from button_frames import frames

CASES = ("escape", "disabled", "removed", "reenabled", "steady", "outside", "reinserted")
WINDOWS = ("window", "window-steady", "window-outside")
FIRES = {"escape", "reenabled", "steady", "window", "window-steady"}
HELD = {"escape", "reenabled", "window", "window-steady"}


def sequence(linux):
    yield ("open" if linux else "rest"), "", ""
    for case in CASES if linux else CASES+WINDOWS:
        for phase in ("held", "interrupted", "before-up", "released", "restored", "fresh", "done"):
            if phase == "before-up" and case in ("disabled", "removed"):
                continue
            yield case+"-"+phase, case, phase


def availability(case, phase):
    if phase == "interrupted" or (phase == "released" and case in ("disabled", "removed")):
        if case in ("removed", "reinserted"):
            return "removed"
        if case in ("disabled", "reenabled", "steady", "outside"):
            return "disabled"
    return "enabled"


def actions(phases, linux):
    unit = 16 if linux else 1  # Route is the fifth button in the Linux grid.
    last = 0
    releases = {}
    for name, case, phase in sequence(linux):
        row = phases[name]
        change = row["actions"]-last
        if phase == "released":
            assert change in (0, unit), (name, change)
            releases[case] = bool(change)
        else:
            assert change == (unit if phase == "done" else 0), (name, change)
        last = row["actions"]
        if linux:
            status = availability(case, phase)
            assert row["buttons"] == (9 if status == "removed" else 10), name
            assert row.get("route_actions") == {"enabled": ["click"], "disabled": [], "removed": None}[status], name
        else:
            assert row["key"] == int(not (case in WINDOWS and phase == "interrupted")), name
    return releases


def grade(folder, theme, linux=False, baseline=False):
    data = json.loads((folder/("focus.json" if linux else "interruptions.json")).read_text())
    scale = data["scale"]
    names = [name for name, _, _ in sequence(linux)]
    if linux:
        assert folder.name == f"{data['backend']}-{scale}"
        assert [row["name"] for row in data["phases"]] == names
        phases = {row["name"]: row for row in data["phases"]}
    else:
        assert scale == 2
        assert not any(data[k] for k in ("increaseContrast", "reduceTransparency", "reduceMotion"))
        phases = data["phases"]
        assert set(phases) == set(names)
    releases = actions(phases, linux)
    missed = [case for case, fired in releases.items() if fired != (case in FIRES)]
    assert missed == (["reenabled", "steady", "window", "window-steady"] if baseline else []), (folder, missed)

    images = frames(folder, names, first=names[0])
    x, y = (90, 170) if linux else (180, 90)
    def sample(image):
        patch = image[(y-9)*scale:(y-7)*scale, (x-8)*scale:(x+8)*scale]
        return np.median(patch, axis=(0, 1))
    idle = sample(images[names[0]])
    faces = {}
    for name, case, phase in sequence(linux):
        frame = images[name]
        assert frame.shape[1] == 360*scale and frame.shape[0] in (340*scale, 341*scale)
        face = sample(frame)
        faces[name] = face.tolist()
        label = frame[(y-5)*scale:(y+5)*scale, (x-13)*scale:(x+13)*scale].astype(int)
        status = availability(case, phase)
        if status == "removed":
            assert abs(label-frame[60*scale, 180*scale]).max() < 5, (folder, name, "not removed")
            continue
        # Check actual foreground polarity in addition to the accessibility receipts.
        extreme = label.min() if theme == "light" else 255-label.max()
        assert (extreme > 14 if status == "disabled" else extreme <= 14), (folder, name, extreme)
        if case in WINDOWS and phase == "interrupted":
            continue  # The inactive-window material has a different baseline.
        held = phase in ("held", "fresh") or (phase == "interrupted" and case == "escape")
        if phase == "before-up":
            held = case in HELD and (not baseline or case == "escape")
        # Native highlights briefly change after reinsertion. Measure the red
        # channel for the direction of the press and retain all RGB medians.
        shift = (face[0]-idle[0]) * (1 if theme == "dark" else -1)
        assert (shift >= 14 if held else abs(shift) < 14), (folder, name, shift)
    frame_ids = dict(zip(names, json.loads((folder/"frames.json").read_text()), strict=True))
    return dict(checkpoints=len(names), released=releases, mismatches=missed, faceRGB=faces,
                frameIDs=frame_ids)


def verify(root, linux=None):
    if linux:
        result = {}
        for name in ("x11-1", "x11-2", "wayland-1", "wayland-2"):
            folder = root/name
            result[name] = grade(folder, linux, linux=True)
            if (folder/"before.json").exists():
                before = json.loads((folder/"before.json").read_text())
                assert name == f"{before['backend']}-{before['scale']}"
                rows = {row["name"]: row for row in before["phases"]}
                old = actions(rows, linux=True)
                assert [case for case in CASES if old[case] != result[name]["released"][case]] == ["steady"]
                result[name]["before"] = old
        return result
    result = {}
    for theme in ("light", "dark"):
        runs = {}
        settings = []
        for source in ("swiftui", "gpui"):
            folder = root/theme/source
            info = json.loads((folder/"interruptions.json").read_text())
            settings.append((info["os"], info["keyboardNavigation"]))
            runs[source] = grade(folder, theme)
        assert settings[0] == settings[1]
        assert runs["swiftui"]["released"] == runs["gpui"]["released"]
        runs["maxFaceMeanError"] = round(max(float(abs(np.array(rgb)-runs["gpui"]["faceRGB"][name]).mean())
                                             for name, rgb in runs["swiftui"]["faceRGB"].items()), 2)
        result[theme] = runs
    if (root/"before").is_dir():
        result["before"] = grade(root/"before", "light", baseline=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--linux", choices=("light", "dark"))
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    result = verify(args.root, args.linux)
    report = args.root/"results.json"
    if args.check_recorded:
        assert json.loads(report.read_text()) == result, report
    else:
        report.write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")
    print("Interrupted buttons, original release and independent next click passed", args.linux or "macOS")
