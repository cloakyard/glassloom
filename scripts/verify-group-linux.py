#!/usr/bin/env python3
"""Check real X11 and Wayland Group traversal against the SwiftUI accessibility replay."""
import argparse
import json
from pathlib import Path
import runpy
import sys

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
GROUP = runpy.run_path(str(HERE / "verify-group-parity.py"))
ROOT = GROUP["PROOF"]
STEPS = GROUP["STEPS"]
KEYS = [None, *"space Tab space Tab 1 shift+Tab Tab 2 0 Tab space 2 shift+Tab r n shift+Tab shift+Tab Tab".split()]


def pack(raw, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads((raw / "group.json").read_bytes())
    data["trace"] = (raw / "window.log").read_text().splitlines()
    data["adapter"] = [line.strip() for line in (raw / "vulkan.txt").read_text().splitlines()
                       if line.strip().startswith(("deviceName", "driverInfo"))]
    frames = []
    for step in STEPS:
        with Image.open(raw / f"{step}.png") as image:
            assert image.size == (360 * data["scale"], 200 * data["scale"])
            frames.append(np.asarray(image.convert("RGB")))
    Image.fromarray(np.vstack(frames)).save(path.with_suffix(".png"))
    path.with_suffix(".json").write_text(json.dumps(data, separators=(",", ":")) + "\n")


def check_tree(row, index, native):
    # Require the original child order and depth. Sorting by x or selecting
    # just the checkboxes would hide the two regressions this replay targets.
    expected = [
        dict(role="application", name="group_probe", children=1),
        dict(role="frame", name="Group probe", children=len(native)),
    ]
    for c in native:
        expected.append(dict(
            role="check box", name=c["label"], children=0,
            rect=[32 + c["x"], 92, 16, 16],
            checked=bool(c["value"]), focused=c["label"] == GROUP["CHILDREN"][index],
            enabled=True, sensitive=True, actions=["click"],
        ))
    assert row["tree"] == expected, (row["step"], row["tree"])


def check_frame(step, items, image, scale, theme, *, checkmark_ink=(22, 27)):
    # Compare the visible boxes, rings and checkmarks to the live tree. The
    # SwiftUI reference supplies positions and values, not colors or focus.
    assert image.shape == (200 * scale, 360 * scale, 3)
    painted = np.abs(image - [56, 143, 163]).max(axis=2) > 10
    for item in items:
        x, y, w, h = map(int, item["rect"])
        patch = image[y*scale:(y+h)*scale, x*scale:(x+w)*scale]
        ink = (patch.min(axis=2) > 200).sum() / scale**2
        assert (checkmark_ink[0] <= ink <= checkmark_ink[1] if item["checked"] else ink == 0), (step, ink)
        # A checked control has a blue fill. An unchecked control darkens
        # the test background in light appearance and lightens it in dark.
        r, g, b = np.median(patch, axis=(0, 1))
        if item["checked"]:
            assert b > 235 and r < 30
        else:
            assert (g > 150 if theme == "dark" else g < 135)
        rim = 3 if item["focused"] else 0
        region = painted[(y-rim)*scale:(y+h+rim)*scale, (x-rim)*scale:(x+w+rim)*scale]
        assert region.any(0).all() and region.any(1).all(), (step, item["name"])
        if rim:
            blue = image[(y-rim)*scale:y*scale, (x+6)*scale:(x+10)*scale, 2]
            assert (blue >= 195).all(), (step, "focus ring")
        region[:] = False
    assert not painted.any(), (step, "extra control, stale ring or wrong position")


def grade(path, theme, scale, backend, native):
    data = json.loads(path.with_suffix(".json").read_bytes())
    assert (data["backend"], data["scale"], data["theme"]) == (backend, scale, theme)
    assert any("llvmpipe" in line for line in data["adapter"])
    assert data["trace"] == [f"group change {name} true" for name in GROUP["CHILDREN"]]
    with Image.open(path.with_suffix(".png")) as image:
        atlas = np.asarray(image.convert("RGB"))
    frames = np.vsplit(atlas, len(STEPS))
    boxes = 0
    # Tab/Shift-Tab are additional focus observations between SwiftUI edits.
    for step, key, index, row, frame in zip(STEPS, KEYS, GROUP["FOCUS"], data["steps"], frames, strict=True):
        assert (row["step"], row["key"]) == (step, key), step
        if step in native:
            controls = native[step]
        check_tree(row, index, controls)
        check_frame(step, row["tree"][2:], frame, scale, theme)
        boxes += len(controls)
    result = dict(os=data["os"], arch=data["arch"], states=len(frames),
                  callbacks=len(data["trace"]), controls=boxes)
    return result, atlas


def verify(folder, capture=None):
    swiftui = GROUP["trace"](ROOT / "swiftui.jsonl")
    native = GROUP["reference"](swiftui)
    assert not GROUP["compare"](swiftui, GROUP["trace"](ROOT / "mac.jsonl"))
    result = {}
    for theme in ("light", "dark"):
        result[theme] = {}
        for scale in (1, 2):
            images = []
            for backend in ("x11", "wayland"):
                name = f"{backend}-{scale}"
                path = folder / theme / name
                if capture:
                    pack(capture / theme / name, path)
                result[theme][name], pixels = grade(path, theme, scale, backend, native)
                images.append(pixels)
            assert np.array_equal(*images), (theme, scale, "X11 and Wayland disagree")
    return result


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without Python optimization so the comparisons are enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, help="directory with both Linux appearance runs")
    args = parser.parse_args()
    dest = args.capture / "replay" if args.capture else ROOT / "linux"
    result = verify(dest, args.capture)
    if args.capture:
        (dest / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    else:
        assert result == json.loads((dest / "results.json").read_bytes())
    print("Group · 152 settled Linux observations, 384 controls, 24 edits and 76 matching X11/Wayland frame pairs")
