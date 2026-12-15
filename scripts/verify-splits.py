#!/usr/bin/env python3
"""Compare pane sizes and divider thickness independently of accessible values."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

REFERENCE = Path(__file__).resolve().parents[1]/"evidence/interaction/splits"
# Expected leading extents exclude the one-point divider. An off-center
# grab keeps its offset, including the half point after hitting a limit.
INITIAL = (199.5, 103.5)
POINTER = dict(initial=INITIAL, miss=INITIAL, grip=(229.5, 103.5), reverse=INITIAL,
               **{"miss-vertical": INITIAL, "grip-vertical": (199.5, 121.5), "reverse-vertical": INITIAL},
               wider=(261.5, 103.5), leading=(88, 103.5), trailing=(287, 103.5), centered=(200, 103.5),
               taller=(200, 131.5), top=(200, 48), bottom=(200, 143), restored=(200, 104))
STATES = tuple(POINTER)
EXTRA = {"up": (200, 96), "wrong-axis": (200, 96), "end": (200, 143), "home": (200, 48),
         "tab": (200, 48), "left": (192, 48), "right": (200, 48),
         "ax-column": (156, 48), "ax-row": (156, 120)}
COLUMNS = {"grip", "reverse", "wider", "leading", "trailing", "centered",
           "tab", "left", "right", "ax-column", "ax-row"}


# UIA moves focus to the edited range. AT-SPI keeps it on the column
# after the last Right key. Require the native focus in the pixels and tree.
UIA_COLUMNS = COLUMNS - {"ax-row"}


def measure(image, scale, theme, name, columns=COLUMNS):
    dark = theme == "dark"
    bg = 30 if dark else 255
    assert np.max(abs(image[110*scale:120*scale, 40*scale:400*scale]-bg)) <= 2, name
    extents = []
    for index, (x, y, width, height) in enumerate(((24, 16, 400, 88), (24, 128, 400, 208))):
        rect = image[y*scale:(y+height)*scale, x*scale:(x+width)*scale]
        if index:
            rect = rect.transpose(1, 0, 2)
        # Full-span, solid panels. Sample inside the borders to ignore chrome.
        profile = rect[len(rect)//2]
        # The Mac window buttons overlap the top left corner of the blue pane.
        delta = np.abs(rect-profile)
        if index == 0:
            delta[:12*scale, :52*scale] = 0
        assert delta.max() <= 2, (name, index, "broken span")
        focused = name in EXTRA and (index == 0) == (name in columns)
        rule = (57 if dark else 229)
        if focused:
            rule = np.array([34, 83, 136] if dark else [137, 186, 239])
        indices = np.flatnonzero(np.max(abs(profile-rule), axis=1) <= 3)
        assert len(indices) == scale and indices[-1]-indices[0]+1 == scale, (name, index, indices)
        edge = int(indices[0])
        # The focus indicator can tint the adjacent three points on either side.
        pad = (3 if focused else 0)*scale
        leading, trailing = profile[:edge-pad], profile[edge+scale+pad:]
        for panel in (leading, trailing):
            assert len(panel) and abs(panel-panel[0]).max() <= 2, (name, index)
        a, b = leading[0], trailing[0]
        if index == 0:
            assert a[2] > a[1] > a[0] and b[0] > b[1] > b[2], name
        else:
            assert a[1] > a[2] > a[0] and b[2] > b[0] > b[1], name
        extents.append(edge/scale)
    return extents


def check_accessibility(tree, frames, *, role="separator", columns=COLUMNS):
    assert tree.keys() == frames.keys()
    for name, sizes in {**POINTER, **EXTRA}.items():
        rows = tree[name]
        assert set(rows) == {"Column width", "Row height"}, name
        for i, label in enumerate(("Column width", "Row height")):
            row = rows[label]
            assert row["role"] == role and row["limits"] == ([88, 287, 8] if i == 0 else [48, 143, 8])
            assert abs(row["value"]-sizes[i]) < .02, (name, label, row)
            assert abs(row["value"]-frames[name][i]) <= .51, (name, label, row)
            focused = name not in ("initial", "miss", "miss-vertical") and (i == 0) == (name in columns)
            assert row["focused"] is focused, (name, label, row)
    return dict(checked_states=len(tree), keyboard_states=7, external_changes=2)


def inspect(folder, scale, theme, metal=False, linux=False, windows=False, web=False):
    expected = {**POINTER, **EXTRA} if linux or windows or web else POINTER
    frames = {}
    for name, positions in expected.items():
        with Image.open(folder/(name+".png")) as im:
            assert im.width == 448*scale and im.height in (352*scale, (352+int(metal))*scale), folder
            image = np.asarray(im.convert("RGB"), dtype=np.int16)
        sizes = measure(image, scale, theme, name, UIA_COLUMNS if windows else COLUMNS)
        assert max(abs(a-b) for a, b in zip(positions, sizes)) <= (.5 if scale == 1 else 0), (folder, name, sizes)
        frames[name] = sizes
    for key in ("miss", "reverse", "miss-vertical", "reverse-vertical"):
        assert frames[key] == frames["initial"], (folder, key)
    result = dict(leading_sizes_pt=frames)
    if linux:
        result["accessibility"] = check_accessibility(json.loads((folder/"accessibility.json").read_text()), frames)
    return result


def compare(native, trial, scale):
    diffs = [max(abs(native["leading_sizes_pt"][key][i]-trial["leading_sizes_pt"][key][i])
                 for key in POINTER) for i in range(2)]
    assert max(diffs) <= (.5 if scale == 1 else 0), diffs
    return dict(pointer_states=len(POINTER), max_column_error_pt=diffs[0], max_row_error_pt=diffs[1],
                divider_thickness_pt=1)


def mac(root, theme):
    folder = root/theme
    conditions = json.loads((folder/"swiftui/conditions.json").read_text())
    assert conditions["scale"] == 2 and conditions["keyWindow"]
    assert conditions["appearance"] == ("NSAppearanceNameDarkAqua" if theme == "dark" else "NSAppearanceNameAqua")
    assert not any(conditions[k] for k in ("increaseContrast", "reduceTransparency", "reduceMotion"))
    windows = json.loads((folder/"gpui/conditions.json").read_text())
    for state in STATES:
        window = windows[state+".png"]
        assert window["applicationActive"] and window["mainWindow"]
        assert all(window[k] == v for k, v in conditions.items())
    native = inspect(folder/"swiftui", 2, theme)
    gpui = inspect(folder/"gpui", 2, theme, True)
    return dict(os=conditions["os"], swiftui=native, gpui=gpui, score=compare(native, gpui, 2))


def linux(root, theme, reference=REFERENCE):
    native = mac(reference, theme)["swiftui"]
    report = {}
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            folder = root/f"{backend}-{scale}"
            run = inspect(folder, scale, theme, linux=True)
            device = next(line.split("=", 1)[1].strip() for line in (folder/"vulkan.txt").read_text().splitlines()
                          if "deviceName" in line)
            report[folder.name] = dict(adapter=device, score=compare(native, run, scale), **run)
    return report


def web(root):
    scores = {}
    for theme in ("light", "dark"):
        native = mac(REFERENCE, theme)["swiftui"]
        for scale in (1, 2):
            key = f"{theme}-{scale}"
            folder = root/key
            trial = inspect(folder, scale, theme, web=True)
            frames = trial["leading_sizes_pt"]
            controls = json.loads((folder/"controls.json").read_text())
            assert controls.keys() == frames.keys()
            for state, rows in controls.items():
                assert len(rows) == 2, (key, state)
                for index, (value, focused) in enumerate(rows):
                    assert value == (POINTER if state in POINTER else EXTRA)[state][index], (key, state, value)
                    assert abs(value-frames[state][index]) <= .51, (key, state, value)
                    expected = state not in ("initial", "miss", "miss-vertical") and (index == 0) == (state in COLUMNS)
                    assert focused is expected, (key, state, index)
            scores[key] = dict(**compare(native, trial, scale), keyboard_states=7, host_changes=2,
                               checked_focus_and_values=len(controls))
    return scores


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--linux", choices=("light", "dark"))
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--web", action="store_true")
    args = parser.parse_args()
    if args.web:
        print(json.dumps(web(args.root)))
        raise SystemExit
    report = linux(args.root, args.linux) if args.linux else {t: mac(args.root, t) for t in ("light", "dark")}
    path = args.root/"results.json"
    if args.check_recorded:
        assert report == json.loads(path.read_text()), path
    else:
        path.write_text(json.dumps(report, indent=2)+"\n")
    for label, row in report.items():
        print("Split layout", label, row["score"])
