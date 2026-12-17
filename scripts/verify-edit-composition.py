"""Verify input method placement and selection history on Wayland and X11."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1] / "evidence/interaction/edit/linux"
TITLE = "A אבג B"
NOTE = TITLE + "\n" + "Wind " * 15 + "end\ne\u0301cho\nNorth\nSouth"
CASES = {"title": (TITLE, 3, 4, 74.5), "note": (NOTE, 3, 4, 136),
         "wrap": (NOTE, 46, 47, 176), "scroll": (NOTE, 99, 104, 204)}
STAGES = ("selected", "marked", "committed", "undo", "pre-cancel", "cancelled", "redo", "restored")
XIM = "zhong guo"
WAYLAND = "🌊東京湾"


def panel_error(folder, scale, row, expected_y):
    path = folder / (row["case"] + ".png")
    with Image.open(path) as image:
        pixels = np.asarray(image.convert("L"))
    left, top, width, height = row["window"]
    assert pixels.shape == (height, round(620 * scale)), path
    boxes = row["boxes"]
    assert len(boxes) == len(XIM), path
    first, y, _, h = boxes[0]
    assert abs(y / scale - expected_y) <= 1 and h > 0, (path, boxes)
    end = first
    for bx, by, bw, bh in boxes:
        assert (by, bh) == (y, h) and bw > 0 and abs(bx - end) <= 1, (path, boxes)
        end = bx + bw

    # Measure the longest uninterrupted ink on the baseline of the mark
    # independently of the accessible character edges.
    ink = pixels[y + h - 1, :width] < 150
    spans = np.flatnonzero(np.diff(np.r_[False, ink, False])).reshape(-1, 2)
    assert len(spans), path
    underline = max(spans, key=lambda r: r[1] - r[0])
    assert tuple(underline) == (first, end), (path, underline, boxes)

    x, popup_y, w, ph = row["candidate"]
    x -= left
    popup_y -= top
    assert 0 <= popup_y - (y + h) <= 15, (path, popup_y, y, h)
    assert 0 <= x < x + w <= pixels.shape[1] and popup_y < popup_y + ph <= height, path
    assert np.ptp(pixels[popup_y:popup_y + ph, x:x + w]) > 120, path
    error = abs(x - first) / scale
    assert error <= 1, (path, x, first)
    return error


def check_seat(folder):
    # The virtual pointer connects to a keyboard-only seat after text focus.
    # Sway must still target the original text-input object after hotplug.
    events = (folder / "seat.txt").read_text().splitlines()
    assert events[0].endswith(".capabilities(2)"), events
    source, action = events[1].split(".", 1)
    assert action.startswith("enter(") and events[2].endswith(".capabilities(3)"), events
    actions = [e.removeprefix(source + ".") for e in events[3:] if not e.startswith("wl_seat")]
    assert actions[:16] == [f'preedit_string("{WAYLAND}", 13, 13)', 'commit_string("東京")',
                            f'preedit_string("{WAYLAND}", 13, 13)', 'preedit_string("", 0, 0)'] * 4, events


def cursor_error(folder, scale, row, expected_y):
    path = folder / (row["case"] + ".png")
    with Image.open(path) as image:
        pixels = np.asarray(image.convert("L"))
    assert pixels.shape == (320 * scale, 396 * scale), path
    boxes = row["boxes"]
    assert len(boxes) == len(WAYLAND), path
    # Sway gets the start of the marked text on the caret's visual line.
    # At the soft wrap, the first two characters fall on the previous row.
    split = row["case"] == "wrap"
    lines = [boxes[:2], boxes[2:]] if split else [boxes]
    for line in lines:
        first, y, _, h = line[0]
        end = first
        for bx, by, bw, bh in line:
            assert (by, bh) == (y, h) and bw > 0 and abs(bx - end) <= 1, (path, boxes)
            end = bx + bw
        ink = pixels[y + h - 1] < 150
        assert not ink[first - 1] and ink[first:end].all() and not ink[end], (path, first, end, y)
    if split:
        assert boxes[0][1] + h == y, path
    x, top, width, height = row["rect"]
    assert abs(top - expected_y) <= 1 and abs(top - y / scale) <= 1, (path, row)
    assert (width, height) == (1, h / scale), (path, row)
    error = abs(x - first / scale)
    assert error <= 1, (path, x, first)
    return error


def grade(folder, scale, wayland):
    if wayland:
        check_seat(folder)
    mark, conversion = (WAYLAND, "東京") if wayland else (XIM, "中国")
    rows = json.loads((folder / "tree.json").read_text())
    assert [(r["case"], r["stage"]) for r in rows] == [(c, s) for c in CASES for s in STAGES], folder
    errors = {}
    for row in rows:
        name, stage = row["case"], row["stage"]
        value, start, end, y = CASES[name]
        preedit = stage in ("marked", "pre-cancel")
        committed = stage in ("committed", "redo")
        replacement = mark if preedit else conversion
        if preedit or committed:
            value = value[:start] + replacement + value[end:]
        assert row["focused"] and row["value"] == value, (folder, row)
        assert row["selection"] == ([] if preedit or committed else [[start, end]]), (folder, row)
        assert row["caret"] == (start + len(replacement) if preedit or committed else end), (folder, row)
        assert bool(row["boxes"]) == (stage == "marked"), row
        key = "rect" if wayland else "candidate"
        if wayland:
            if stage != "selected":
                assert row["commits"] > previous, (folder, row)
            previous = row["commits"]
        else:
            assert row["window"] == [0, 72, round(396 * scale), round(320 * scale)], (folder, row)
            assert bool(row["candidate"]) == preedit, (folder, row)
        if stage == "marked":
            position = row[key]
            check = cursor_error if wayland else panel_error
            errors[name] = check(folder, scale, row, y)
        elif stage == "pre-cancel":
            assert row[key] == position, (folder, row)
    kind = "Wayland anchors" if wayland else "XIM panels"
    print(f"{scale}×  {len(rows)} edits and selections, {len(errors)} {kind}, "
          f"largest horizontal offset {max(errors.values()):g} pt")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--x11", type=Path)
    parser.add_argument("--wayland", type=Path)
    args = parser.parse_args()
    if args.x11 or not args.wayland:
        for scale in (1, 1.25, 1.5, 2):
            grade((args.x11 or ROOT / "xim") / str(scale), scale, False)
    if args.wayland or not args.x11:
        for scale in (1, 2):
            grade((args.wayland or ROOT / "wayland-ime") / str(scale), scale, True)
