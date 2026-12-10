#!/usr/bin/env python3
"""Compare native UIA text ranges, painted selection and password masking with SwiftUI."""
import argparse
import hashlib
import json
from pathlib import Path
import re

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1] / "evidence/interaction/fields/ranges"
PLAIN = ("name", "two-words", "second", "replace", "undo-edit", "first", "whole",
         "unicode-pair", "unicode-replaced", "unicode-undo")
MASKED = {"masked-three": "masked-three", "masked-cut": "blocked-cut", "masked-copy": "blocked-copy"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def native_states(folder):
    states = {}
    for line in (folder / "states.txt").read_text().splitlines():
        name, text, masked, focus, start, length, clipboard = re.fullmatch(
            r"(\S+) name=(.*?) masked=(\d+) focus=(\w+) selection=(\d+)\+(\d+) clip=(\w+) submits=\d+", line).groups()
        states[name] = (text, int(masked), focus, int(start), int(length), clipboard)
    return states


def pixels(path):
    with Image.open(path) as image:
        return np.array(image.convert("RGB"), dtype=np.int16)


def columns(image, rect, scale, *, dots=False):
    x, y, width, height = rect
    first = round((x + 3) * scale)
    mid = round((y + height / 2) * scale)
    last = round((x + min(width - 3, 45 if dots else width)) * scale)
    crop = image[mid - 7 * scale:mid + 7 * scale, first:last]
    if dots:
        dark = np.max(crop, axis=2) < 155
        ink = np.flatnonzero(dark.sum(axis=0) >= 2 * scale)
        return [round((first + r[0]) / scale - x, 2)
                for r in np.split(ink, np.flatnonzero(np.diff(ink) > 1) + 1) if r.size]
    # Inspect the full highlight height. The glyph at the first selected position
    # can hide the background along most of the central band.
    crop = image[round((y + 2) * scale):round((y + height - 1) * scale), first:last]
    mask = np.max(np.abs(crop - (186, 214, 251)), axis=2) < 10
    cols = np.flatnonzero(mask.sum(axis=0) >= 3 * scale)
    if not cols.size:
        return []
    return [round((first + cols[0]) / scale - x, 2), round((first + cols[-1] + 1) / scale - x, 2)]


def grade(folder, native):
    states = native_states(native)
    rows = read(folder / "ranges.json")
    windows = {r["state"]: r for r in read(folder / "observations.json")["states"]}
    assert set(rows) == set(PLAIN) | set(MASKED) and set(windows) == {"initial", *rows}
    assert read(native / "conditions.json")["scale"] == 2
    assert len({r["window"] for r in windows.values()}) == 1
    result = {"plain": {}, "password": {}}
    for name, row in rows.items():
        ref = MASKED.get(name, name)
        value, count, focus, start, length, clipboard = states[ref]
        secret = name in MASKED
        assert row["focus"] == ("Enter password" if secret else "Enter name") and focus == ("password" if secret else "name")
        assert windows[name]["dpi"] == 96
        assert row["password"] == dict(protected=True, has_text_pattern=False, has_value_pattern=False, children=0), name
        frame = folder / (name + ".png")
        assert hashlib.sha256(frame.read_bytes()).hexdigest() == row["sha256"], name
        controls = windows[name]["automation"]["controls"]
        field, = [c for c in controls if c["role"] == "Edit" and c["name"] == row["focus"]]
        mac_rect = (56, 133 if secret else 71, 304, 24)
        win = columns(pixels(frame), field["rect"], 1, dots=secret)
        mac = columns(pixels(native / (ref + ".png")), mac_rect, 2, dots=secret)
        assert value == row["value"], name
        if secret:
            assert clipboard == "unicode" and row["clipboard_preserved"] and len(win) == len(mac) == count == 3, (name, win, mac)
            result["password"][name] = dict(dots=count, clipboard_preserved=True,
                                            windows_dot_starts_pt=win, swiftui_dot_starts_pt=mac)
        else:
            selected = value.encode("utf-16-le")[start * 2:(start + length) * 2].decode("utf-16-le")
            assert row["start_utf16"] == start and row["selected"] == selected, (name, row, start, selected)
            sample = dict(start_utf16=start, length_utf16=length, selected=selected)
            if length:
                rect, = row["rectangles"]
                provider = [rect["x"], rect["x"] + rect["w"]]
                assert rect["h"] > 0 and len(win) == len(mac) == 2, (name, rect, win, mac)
                error = max(abs(x-y) for x,y in zip(provider, win))
                assert error <= 1.5, (name, provider, win)
                sample.update(provider_vs_pixels_pt=round(error, 2), windows_highlight_pt=win, swiftui_highlight_pt=mac)
            else:
                assert not win and not mac, (name, win, mac)
            result["plain"][name] = sample
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path, default=ROOT / "windows/light")
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    result = grade(args.directory, ROOT / "light/swiftui")
    path = args.directory / "results.json"
    if args.check_recorded:
        assert read(path) == result, path
    else:
        path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print(f"Matched {len(PLAIN)} plain ranges and {len(MASKED)} protected field states against SwiftUI")
