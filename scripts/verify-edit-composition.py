"""Verify input method placement and selection history on Linux, Windows and macOS."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image

from candidate_panels import adjacent, verify as verify_candidates

ROOT = Path(__file__).resolve().parents[1] / "evidence/interaction/edit/linux"
TITLE = "A אבג B"
NOTE = TITLE + "\n" + "Wind " * 15 + "end\ne\u0301cho\nNorth\nSouth"
CASES = {"title": (TITLE, 3, 4, 74.5), "note": (NOTE, 3, 4, 136),
         "wrap": (NOTE, 46, 47, 176), "scroll": (NOTE, 99, 104, 204)}
STAGES = ("selected", "marked", "committed", "undo", "pre-cancel", "cancelled", "redo", "restored")
PINYIN = "zhong guo"
WAYLAND = "🌊東京湾"


def panel_error(folder, scale, row, expected_y):
    path = folder / (row["case"] + ".png")
    with Image.open(path) as image:
        pixels = np.asarray(image.convert("L"))
    left, top, width, height = row["window"]
    assert pixels.shape == (height, round(620 * scale)), path
    boxes = row["boxes"]
    assert len(boxes) == len(PINYIN), path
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

    anchor = [left + first, top + y, end - first, h]
    assert adjacent(anchor, row["candidate"], scale), (path, anchor, row["candidate"])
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
    long = f'preedit_string("{WAYLAND}", 13, 13)'
    clear = 'preedit_string("", 0, 0)'
    trial = [long, 'commit_string("東京")', long, clear]
    reflow = ['preedit_string("みず", 6, 6)', long] * 2 + [
        f'preedit_string("{WAYLAND}", 4, 4)', f'preedit_string("{WAYLAND}", 7, 10)', clear,
    ]
    hide = f'preedit_string("{WAYLAND}", -1, -1)'
    toggle = [long, hide, *trial]
    assert actions == toggle + trial + toggle + reflow + trial, events


def cursor_error(folder, scale, row, expected_y, *, name=None, mark=WAYLAND):
    path = folder / ((name or row["case"]) + ".png")
    with Image.open(path) as image:
        pixels = np.asarray(image.convert("L"))
    assert pixels.shape == (320 * scale, 396 * scale), path
    boxes = row["boxes"]
    assert len(boxes) == len(mark), path
    # Sway gets the start of the marked text on the caret's visual line.
    # At the soft wrap, the first two characters fall on the previous row.
    split = row["case"] == "wrap" and mark == WAYLAND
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
        if row["caret"] == CASES["wrap"][1] + 1:
            first, y, _, h = boxes[0]
    x, top, width, height = row["rect"]
    assert abs(top - expected_y) <= 1 and abs(top - y / scale) <= 1, (path, row)
    assert (width, height) == (1, h / scale), (path, row)
    error = abs(x - first / scale)
    assert error <= 1, (path, x, first)
    return error


def grade_cursor_visibility(folder, name, scale):
    def pixels(suffix):
        with Image.open(folder / f"{name}{suffix}.png") as image:
            return np.asarray(image.convert("RGB"), dtype=np.int16)

    shown = pixels("")
    hidden = pixels("-hidden")
    assert np.array_equal(shown, pixels("-convert")), (folder, name, "caret did not return")
    blue = (abs(shown - [0, 122, 255]) <= 4).all(axis=2)
    assert not (abs(hidden - [0, 122, 255]) <= 4).all(axis=2).any(), (folder, name)
    ys, xs = np.where(blue)
    height = (15 if name == "title" else 18) * scale
    assert len(np.unique(ys)) == height and np.ptp(xs) < 2 * scale, (folder, name)
    # Nothing outside the narrow insertion stroke may change. In particular,
    # the marked underline and selection history must survive this request.
    y, x = np.where((shown != hidden).any(axis=2))
    assert np.ptp(x) <= 2 * scale and np.ptp(y) + 1 == height, (folder, name)


def grade_reflow(folder, scale):
    rows = json.loads((folder / "reflow.json").read_text())
    note, start, end, y = CASES["wrap"]
    expected = [("みず", 2, y - 20), (WAYLAND, 4, y)] * 2 + [(WAYLAND, 1, y - 20), (WAYLAND, 3, y)]
    for i, ((mark, offset, top), row) in enumerate(zip(expected, rows[:-1], strict=True)):
        assert row["focused"] and row["stage"] == "marked" and row["case"] == "wrap", row
        assert row["value"] == note[:start] + mark + note[end:], row
        assert row["caret"] == start + offset, row
        assert row["selection"] == ([[start + 2, start + 3]] if i == 5 else []), row
        assert row["updates"] == [row["rect"]], row
        cursor_error(folder, scale, row, top, name=f"reflow-{i}", mark=mark)
    short, long, again, expanded, inside, segment, restored = rows
    assert short["rect"] == again["rect"] == inside["rect"], folder
    assert long["rect"] == expanded["rect"] == segment["rect"], folder
    assert inside["boxes"] == segment["boxes"] == expanded["boxes"], folder
    # A UTF-8 offset of 4 lands immediately after 🌊. Bytes 7..10
    # select 京 on the next row. Check the paint independently of AT-SPI.
    for i, color in ((4, [0, 122, 255]), (5, [186, 214, 251])):
        with Image.open(folder / f"reflow-{i}.png") as image:
            pixels = np.asarray(image.convert("RGB"), dtype=int)
        ys, xs = np.where((abs(pixels - color) <= 2).all(axis=2))
        x, top, width, height = expanded["boxes"][i - 3]
        assert xs.size and xs.min() == x and ys.max() == top + height - scale - 1, (folder, i)
        if i == 4:
            assert xs.max() - x + 1 <= 2 * scale and ys.min() == top + scale, folder
        else:
            assert xs.max() == x + width - 1 and ys.min() == top, folder
    assert restored["focused"] and restored["value"] == note and restored["caret"] == end, restored
    assert restored["selection"] == [[start, end]] and restored["stage"] == "cancelled", restored


def check_edit(folder, row, mark, conversion):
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
    return y, preedit


def grade(folder, scale, wayland):
    if wayland:
        check_seat(folder)
        grade_reflow(folder, scale)
        for name in ("title", "wrap"):
            grade_cursor_visibility(folder, name, scale)
    mark, conversion = (WAYLAND, "東京") if wayland else (PINYIN, "中国")
    rows = json.loads((folder / "tree.json").read_text())
    assert [(r["case"], r["stage"]) for r in rows] == [(c, s) for c in CASES for s in STAGES], folder
    errors = {}
    for row in rows:
        name, stage = row["case"], row["stage"]
        y, preedit = check_edit(folder, row, mark, conversion)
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


def panel_origin(pixels, scale):
    # Fcitx Classic UI highlights its first candidate with a solid grey
    # rectangle inside a 2 pt frame. Locate it without using either API.
    grey = np.ptp(pixels, axis=2) <= 3
    grey &= (pixels[:, :, 0] >= 110) & (pixels[:, :, 0] <= 179)
    for y in np.flatnonzero(grey.sum(axis=1) > 25 * scale):
        spans = np.flatnonzero(np.diff(np.r_[False, grey[y], False])).reshape(-1, 2)
        for x, end in spans:
            if end - x > 25 * scale:
                return x - 2 * scale, y - 2 * scale
    raise ValueError("No highlighted Fcitx candidate")


def grade_panels(folder):
    rows = json.loads((folder / "tree.json").read_text())
    stages = ("selected", "marked", "marked", "marked", *STAGES[2:])
    assert [(r["case"], r["stage"]) for r in rows] == [(c, s) for c in CASES for s in stages], folder
    offsets = []
    for i, row in enumerate(rows):
        step = i % len(stages)
        scale = 2 if step == 2 else 1
        assert row["scale"] == scale, row
        y, preedit = check_edit(folder, row, PINYIN, "中国")
        assert bool(row["popup"]) == preedit, row
        if row["stage"] != "marked":
            continue
        position = ("start", "moved", "back")[step - 1]
        path = folder / (row["case"] + "-" + position + ".png")
        frame = row["window"]
        original = rows[i - step]["window"]
        assert frame == dict(original, x=original["x"] + (scale - 1) * 1024), path
        with Image.open(path) as image:
            pixels = np.asarray(image.convert("RGB"))
            ink = np.asarray(image.convert("L")) < 150
        assert pixels.shape == (320 * scale, 640 * scale, 3), path
        px, py = panel_origin(pixels, scale)
        x, top, width, height = row["rect"]
        assert row["popup"] == [0, -height, width, height], path
        assert (px, py) == (x * scale, (top + height) * scale), (path, px, py, row["rect"])
        boxes = row["boxes"]
        assert len(boxes) == len(PINYIN), path
        first, by, _, bh = boxes[0]
        assert abs(by / scale - y) <= 1 and (width, height * scale) == (1, bh), path
        end = first
        for bx, ty, w, h in boxes:
            assert (ty, h) == (by, bh) and w > 0 and abs(bx - end) <= 1, (path, boxes)
            end = bx + w
        line = ink[by + bh - scale:by + bh]
        assert line[:, first:end].all() and not line[:, [first - 1, end]].any(), path
        assert 0 <= py - by - bh < scale, (path, py, by + bh)
        assert abs(px - first) <= scale / 2, (path, px, first)
        offsets.append(abs(px - first) / scale)
        if position == "back":
            assert rows[i-2]["boxes"] == boxes and rows[i-2]["rect"] == row["rect"], path
    moves = json.loads((folder / "cursor.json").read_text())
    title = rows[2]
    expected = [("Left", 8), ("Left", 7), ("Home", 0), ("Right", 1), ("End", 9)]
    for move, (key, offset) in zip(moves, expected, strict=True):
        assert move["key"] == key and move["cursor"] == [offset, offset], move
        assert move["caret"] == CASES["title"][1] + offset and not move["selection"], move
        for field in ("case", "stage", "scale", "value", "boxes", "rect", "popup", "focused"):
            assert move[field] == title[field], (field, move)
    print(f"{len(rows)} edits and selections, {len(moves)} cursor moves, {len(offsets)} visible Wayland panels, "
          f"largest horizontal offset {max(offsets):g} pt")


def grade_appkit(path):
    """Check UTF-16 coverage and screen geometry independently of AppKit."""
    frames = json.loads(path.read_text())
    mark_units = len("🌊東京湾 North South West Return".encode("utf-16-le")) // 2
    expected = []
    for field, start in (("Trail name", 3), ("Route", 43)):
        if field == "Route":
            expected.append((field, "hard break", [0, len(NOTE)]))
        expected.extend([(field, "first fragment", [start, mark_units]),
                         (field, "end caret", [start + mark_units, 0]),
                         (field, "inside caret", [start + 2, 0])])

    def edges(rect):
        x, y, width, height = rect
        assert width > 0 and height > 0, rect
        return np.array([x, y, x + width, y + height])

    errors = []
    for row, (field, stage, query) in zip(frames, expected, strict=True):
        assert (row["field"], row["stage"], row["query"]) == (field, stage, query), row
        start, length = row["actual"]
        assert start == query[0], row
        if stage == "hard break":
            assert length == NOTE.index("\n") + 1, row
        elif stage == "first fragment" and field == "Route":
            assert 2 < length < mark_units, row
        else:
            assert length == query[1], row
        error = np.max(np.abs(edges(row["rect"]) - edges(row["ax"])))
        assert error < 1, row
        errors.append(error)
    print(f"{len(frames)} AppKit ranges, largest difference from Accessibility {max(errors):g} pt")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--x11", type=Path)
    parser.add_argument("--wayland", type=Path)
    parser.add_argument("--panels", type=Path)
    parser.add_argument("--windows", type=Path)
    parser.add_argument("--appkit", type=Path)
    args = parser.parse_args()
    saved = not any(vars(args).values())
    if args.x11 or saved:
        for scale in (1, 1.25, 1.5, 2):
            grade((args.x11 or ROOT / "xim") / str(scale), scale, False)
    if args.wayland or saved:
        for scale in (1, 2):
            grade((args.wayland or ROOT / "wayland-ime") / str(scale), scale, True)
    if args.panels or saved:
        grade_panels(args.panels or ROOT / "wayland-panel")
    if args.appkit or saved:
        grade_appkit(args.appkit or ROOT.parent / "macos/text-input.json")
    if saved:
        verify_candidates(json.loads((ROOT.parent / "macos/pinyin.json").read_text()))
    if args.windows or saved:
        check = Path(__file__).resolve().parents[1] / "ports/windows/edit_ime.py"
        subprocess.run([sys.executable, check, args.windows or ROOT.parent / "windows/ime"], check=True)
