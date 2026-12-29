#!/usr/bin/env python3
"""Check public drawing interactions against SwiftUI contour and symbol renders."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

BASE = Path(__file__).resolve().parent
MAC = runpy.run_path(str(BASE / "verify-desktop-canvas.py"))
SHAPES = MAC["BASE"]


def plan():
    contours = []
    for state in SHAPES["STATES"]:
        contours.append(state if state == "standard" else state + " c")
        for x in (32, 56, 104, 152, 208, 232, 280, 328):
            contours.append(f"{state}-{x} {x} 260")
    return [
        dict(mode="paths", drawing=True, width=560, height=360, steps=[
            "start", "miss 27 195", "hit 53 227", "top 105 241", "rotated 155 272",
            "flipped 244 235", "sheared 264 295", "tab Tab", "next space",
            "offset 71 227", "reverse invoke Next", "mirrored 315 227",
            "restored c", "again c", "back c", "home c",
        ]),
        dict(mode="contours", contours=True, width=560, height=360, steps=contours),
    ]


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def steps(root, case):
    folder = root / case["mode"]
    rows = read(folder / "states.json")
    names = [line.split()[0] for line in case["steps"]]
    assert [row["step"] for row in rows] == names, folder
    for row in rows:
        path = folder / (row["step"] + ".png")
        with Image.open(path) as frame:
            assert frame.size == (case["width"], case["height"]), path
            yield row, np.array(frame.convert("RGB"), dtype=np.int16)


def contours(root, case, swift):
    """Each hit must reach the expected contour without changing the drawing."""
    native, hits = {}, []
    for state in SHAPES["STATES"]:
        sample = "standard" if state == "restored" else state
        target = MAC["native"](MAC["ARCHIVE"], "light", sample)
        native[state] = SHAPES["masks"](target, "light", state)
        for i, inside in enumerate(swift["hits"][sample + "-contour"]):
            shape = "winding" if i < 4 else "even"
            hits.append(shape + ("-inside" if inside else "-outside"))
    assert hits == SHAPES["expected_hits"]()
    masks, observed = {}, []
    for row, image in steps(root, case):
        name = row["step"]
        if name in SHAPES["STATES"]:
            assert abs(image[40:326, 10] - 240).max() <= 3, name
            masks[name] = SHAPES["masks"](image.repeat(2, 0).repeat(2, 1), "light", name)
            if name == "standard":
                start = image
            if name == "restored":
                assert np.array_equal(start, image), "shape restoration"
            current = image
        else:
            observed.append(hits[len(observed)])
            assert np.array_equal(current, image), f"unexpected redraw on {name}"
        assert row["status"]["hits"] == observed, name
    assert observed == hits
    return SHAPES["compare"]((native, hits), (masks, observed), 1)["score"]


def symbols(root, case, windows, swift):
    painted = {}
    index, hit, focused = 0, -1, False
    for (row, image), line in zip(steps(root, case), case["steps"], strict=True):
        name, *action = line.split()
        if action and action[0] in ("c", "space", "invoke"):
            index, hit = (index + 1) % 3, -1
        elif len(action) == 2:
            pixel = swift["points"].index(list(map(int, action)))
            hit = swift["hits"][SHAPES["STATES"][index]][pixel]
        focused |= name == "tab"
        assert row["status"] == {"index": index, "hit": hit}, name
        buttons = [p for p in row["peers"] if p["role"] == ("Button" if windows else "button")]
        assert len(buttons) == 1, name
        button = buttons[0]
        assert button["name"] == "Next" and button["enabled"], name
        assert button["focused"] == focused, name
        x, y, w, h = button["bounds"]
        assert abs(x - 246) <= 1 and y == 5 and 50 <= w <= 68 and h == 28, button
        # Probe only the ring outside the button. LCD font antialiasing can
        # introduce blue fringe pixels inside an unfocused label.
        band = image[:38, x - 5 : x + w + 5]
        mask = band[:, :, 2] - band[:, :, 0] > 40
        mask[y:y + h, 5:5 + w] = False
        blue = int(mask.sum())
        assert (blue > 200 if focused else blue == 0), (name, blue)
        if name == "start":
            initial = image
        if name in ("miss", "restored", "home"):
            assert np.array_equal(image[38:], initial[38:]), name
        try:
            painted[name] = MAC["compare"](image, index, hit, "light", 1)
        except AssertionError as error:
            raise AssertionError(f"{name}: {error}") from error
    return painted


def grade(root):
    host = read(root / "host.json")
    windows = host["os"] == "Windows 11"
    if windows:
        assert host["build"] and host["dpi"] == 96
    else:
        assert host["machine"] == "aarch64" and host["backend"] == "x11" and host["scale"] == 1
    swift = read(MAC["ARCHIVE"] / "swiftui/input.json")
    assert swift["scale"] == 2 and not any(
        swift[key] for key in ("reduceMotion", "increaseContrast", "reduceTransparency")
    )
    marks, shapes = plan()
    return dict(host=host, contours=contours(root, shapes, swift), symbols=symbols(root, marks, windows, swift))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--plan", type=Path)
    action.add_argument("--captures", type=Path)
    args = parser.parse_args()
    if args.plan:
        args.plan.write_text(json.dumps(plan(), indent=2) + "\n")
    else:
        print(json.dumps(grade(args.captures), indent=2))
