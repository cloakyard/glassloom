#!/usr/bin/env python3
"""Compare single-line editing, protected exports, focus rings, selections and masked glyphs."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

REFERENCE = Path(__file__).resolve().parents[1]/"evidence/interaction/fields"
# Freeze the expected state independently of the shared input file and the captured log.
# name, mask length, focused field, UTF-16 selection, clipboard class, submissions
STATES = {
    "initial": ("", 0, "none", "0+0", "empty", 0),
    "name": ("", 0, "name", "0+0", "empty", 0),
    "letter": ("l", 0, "name", "1+0", "empty", 0),
    "word": ("la", 0, "name", "2+0", "empty", 0),
    "third": ("lak", 0, "name", "3+0", "empty", 0),
    "fourth": ("lake", 0, "name", "4+0", "empty", 0),
    "left": ("lake", 0, "name", "3+1", "empty", 0),
    "pair": ("lake", 0, "name", "2+2", "empty", 0),
    "copy": ("lake", 0, "name", "2+2", "pair", 0),
    "collapse": ("lake", 0, "name", "4+0", "pair", 0),
    "paste": ("lakeke", 0, "name", "6+0", "pair", 0),
    "all": ("lakeke", 0, "name", "0+6", "pair", 0),
    "cut": ("", 0, "name", "0+0", "full", 0),
    "restore": ("lakeke", 0, "name", "6+0", "full", 0),
    "shorten": ("lakek", 0, "name", "5+0", "full", 0),
    "password": ("lakek", 0, "password", "0+0", "full", 0),
    "mask": ("lakek", 1, "password", "1+0", "full", 0),
    "more": ("lakek", 2, "password", "2+0", "full", 0),
    "three": ("lakek", 3, "password", "3+0", "full", 0),
    "select": ("lakek", 3, "password", "0+3", "full", 0),
    "blocked-copy": ("lakek", 3, "password", "0+3", "full", 0),
    "blocked-cut": ("lakek", 3, "password", "0+3", "full", 0),
    "replace": ("lakek", 1, "password", "1+0", "full", 0),
    "append": ("lakek", 2, "password", "2+0", "full", 0),
    "erase": ("lakek", 1, "password", "1+0", "full", 0),
    "submit": ("lakek", 1, "password", "0+1", "full", 1),
    "previous": ("lakek", 1, "name", "0+5", "full", 1),
    "at-end": ("lakek", 1, "name", "5+0", "full", 1),
    "trim": ("lake", 1, "name", "4+0", "full", 1),
    "space": ("lake ", 1, "name", "5+0", "full", 1),
    "next-l": ("lake l", 1, "name", "6+0", "full", 1),
    "next-la": ("lake la", 1, "name", "7+0", "full", 1),
    "next-lak": ("lake lak", 1, "name", "8+0", "full", 1),
    "two-words": ("lake lake", 1, "name", "9+0", "full", 1),
    "jump-back": ("lake lake", 1, "name", "5+0", "full", 1),
    "jump-home": ("lake lake", 1, "name", "0+0", "full", 1),
    "jump-next": ("lake lake", 1, "name", "4+0", "full", 1),
    "extend-word": ("lake lake", 1, "name", "4+5", "full", 1),
    "end-word": ("lake lake", 1, "name", "9+0", "full", 1),
    "select-word": ("lake lake", 1, "name", "5+4", "full", 1),
    "end-selection": ("lake lake", 1, "name", "9+0", "full", 1),
    "delete-word": ("lake ", 1, "name", "5+0", "full", 1),
    "delete-first": ("", 1, "name", "0+0", "full", 1),
    "paste-word": ("lakeke", 1, "name", "6+0", "full", 1),
    "word-home": ("lakeke", 1, "name", "0+0", "full", 1),
    "delete-next": ("", 1, "name", "0+0", "full", 1),
}


# A separate, initially empty editing session. Undo restores the range
# replaced by a typing group, including both characters of a repeated delete.
def entry(value, selection, clip="empty"):
    return (value, 0, "name", selection, clip, 0)


# Separate width samples. No size or position is fitted to these values.
SAMPLES = dict(city="Portland", surname="Williamson", file="Report2026", numbers="0123456789",
               wide="WWWM", narrow="illimitable", mixed="Mountain View", pairing="AVATAR",
               email="user@example.org", path="src/main.rs")
TYPOGRAPHY = {
    "initial": STATES["initial"],
    "name": STATES["name"],
    **{key: entry(value, f"0+{len(value)}") for key, value in SAMPLES.items()},
}


PHRASE = "lake lake"
EDITING = {
    "initial": STATES["initial"],
    "name": STATES["name"],
    **{key: entry(PHRASE[:n], f"{n}+0") for n, key in enumerate(
        ("letter", "word", "third", "fourth", "space", "next-l", "next-la", "next-lak", "two-words"), 1)},
    "undo-typing": entry("", "0+0"),
    "redo-typing": entry(PHRASE, "9+0"),
    "drag-right": entry(PHRASE, "0+2"),
    "drag-left": entry(PHRASE, "2+7"),
    "reset": entry(PHRASE, "9+0"),
    "second": entry(PHRASE, "5+4"),
    "replace": entry("lake l", "6+0"),
    "append": entry("lake la", "7+0"),
    "undo-edit": entry(PHRASE, "5+4"),
    "redo-edit": entry("lake la", "7+0"),
    "restore": entry(PHRASE, "5+4"),
    "branch": entry("lake k", "6+0"),
    "stale-redo": entry("lake k", "6+0"),
    "undo-branch": entry(PHRASE, "5+4"),
    "first": entry(PHRASE, "0+4"),
    "whole": entry(PHRASE, "0+9"),
    "cut-all": entry("", "0+0", "phrase"),
    "undo-cut": entry(PHRASE, "0+9", "phrase"),
    "redo-cut": entry("", "0+0", "phrase"),
    "paste-all": entry(PHRASE, "9+0", "phrase"),
    "undo-paste": entry("", "0+0", "phrase"),
    "redo-paste": entry(PHRASE, "9+0", "phrase"),
    "remove": entry("lake lak", "8+0", "phrase"),
    "remove-again": entry("lake la", "7+0", "phrase"),
    "undo-delete": entry(PHRASE, "7+2", "phrase"),
    "redo-delete": entry("lake la", "7+0", "phrase"),
}


# Linux-only requests inserted between the last typed letter and the first
# word jump. They must restore the caret before the shared trace resumes.
ACTIONS = {"ax-select": ("lake lake", 1, "name", "0+4", "full", 1),
           "ax-caret": ("lake lake", 1, "name", "9+0", "full", 1)}


def check_trace(folder, states=STATES):
    expected = [f"{key} name={plain} masked={count} focus={focus} selection={sel} clip={clip} submits={submits}"
                for key, (plain, count, focus, sel, clip, submits) in states.items()]
    assert (folder/"states.txt").read_text().splitlines() == expected, folder


def read(path, scale, metal=False):
    with Image.open(path) as im:
        y = 32*scale if metal else 0
        assert im.width == 416*scale and im.height-y in (206*scale, (206+int(metal))*scale), path
        return np.asarray(im.convert("RGB"), dtype=np.int16)[y:y+206*scale]


def bounds(mask, scale, left=0, top=0):
    y, x = np.where(mask)
    assert x.size, ("missing ink", left, top)
    return [float(x.min()/scale+left), float(y.min()/scale+top),
            float((x.max()+1)/scale+left), float((y.max()+1)/scale+top)]


def measure(image, scale, theme, name, states=STATES):
    plain, count, focus, selection, _, _ = (states if name in states else ACTIONS)[name]
    r, g, b = image.transpose(2, 0, 1)
    blue = b-r > 42
    end = 260 if states is TYPOGRAPHY else 140
    # Only a focus ring crosses the empty right side of a field.
    left, right, threshold = (260, 345, 75) if states is TYPOGRAPHY else (155, 300, 120)
    rows = np.flatnonzero(blue[:, left*scale:right*scale].sum(axis=1) > threshold*scale)
    ring = []
    if focus == "none":
        assert not rows.size, name
    else:
        cy = 83 if focus == "name" else 145
        assert rows.size and 4 <= rows.size/scale <= 10, (name, rows)
        ring = [float(rows[0]/scale), float((rows[-1]+1)/scale)]
        assert error(ring, [cy-15, cy+15]) <= 1.5, (name, ring)
    highlight = []
    selection_rgb = (186, 214, 251) if theme == "light" else (71, 98, 136)
    selected = np.max(abs(image - np.array(selection_rgb, dtype=np.int16)), axis=2) < 10
    for field, y in (("name", 83), ("password", 145)):
        area = selected[(y-10)*scale:(y+10)*scale, 60*scale:end*scale]
        # A caret occupies at most two columns in points. Ignore colored font fringes.
        cols = np.flatnonzero(area.sum(axis=0) >= 6*scale)
        if field == focus and not selection.endswith("+0"):
            assert cols.size >= 4*scale, (name, field)
            highlight = [float(cols[0]/scale+60), float((cols[-1]+1)/scale+60)]
        else:
            assert cols.size <= 2*scale, (name, field, cols)
    dots = []
    if count:
        strip = image[135*scale:155*scale, 60*scale:350*scale]
        ink = ((strip.mean(axis=2) < 145) & (strip[:, :, 2] < 225)) if theme == "light" else strip.mean(axis=2) > 150
        cols = np.flatnonzero(ink.any(axis=0))
        for run in np.split(cols, np.flatnonzero(np.diff(cols) > 1)+1):
            assert run.size, name
            dot = bounds(ink[:, run], scale, 60+run[0]/scale, 135)
            assert error(dot, [63+8*len(dots), 142, 69+8*len(dots), 148]) <= 1.5, (name, dot)
            dots.append(dot)
        assert len(dots) == count, (name, dots)
    # Measure the visible plain value separately, ignoring the placeholder and blue caret.
    text = []
    if plain:
        strip = image[74*scale:93*scale, 60*scale:end*scale]
        ink = ((strip.mean(axis=2) < 145) & (strip[:, :, 2] < 225)) if theme == "light" else strip.mean(axis=2) > 150
        text = bounds(ink, scale, 60, 74)
    return dict(ring_pt=ring, selection_pt=highlight, mask_pt=dots, text_pt=text)


def inspect(folder, scale, theme, metal=False, states=STATES):
    check_trace(folder, states)
    frames = {name: measure(read(folder/(name+".png"), scale, metal), scale, theme, name, states)
              for name in states}
    if states is TYPOGRAPHY:
        for key in SAMPLES:
            start, end = frames[key]["selection_pt"]
            left, _, right, _ = frames[key]["text_pt"]
            assert abs(start-62) <= 1 and 20 < end-start < 180, (key, start, end)
            assert abs(start-left) <= 3 and abs(end-right) <= 3, (key, left, right)
        return frames
    if states is EDITING:
        for before, after in [("second", "undo-edit"), ("append", "redo-edit"), ("second", "restore"),
                              ("branch", "stale-redo"), ("second", "undo-branch"), ("whole", "undo-cut"),
                              ("paste-all", "redo-paste"), ("remove-again", "redo-delete")]:
            # A blinking native caret can cover the last half-point of ink.
            assert error(frames[before]["text_pt"], frames[after]["text_pt"]) <= 0.5, (folder, before, after)
            for key in ("selection_pt", "ring_pt"):
                assert frames[before][key] == frames[after][key], (folder, before, after, key)
        # The two opposite drags partition the line at the same insertion point.
        a, b, first, second, whole, deleted = [frames[k]["selection_pt"] for k in
            ("drag-right", "drag-left", "first", "second", "whole", "undo-delete")]
        assert error([a[0], b[1]], whole) <= 1 and abs(a[1]-b[0]) <= 1, (folder, a, b)
        assert first[0] == whole[0] and a[1] < first[1] < second[0] < deleted[0], folder
        assert deleted[1] == second[1] == whole[1], folder
        assert frames["remove-again"]["text_pt"][2] < frames["remove"]["text_pt"][2] < frames["redo-paste"]["text_pt"][2]
        return frames
    for before, after in [("pair", "copy"), ("paste", "restore"), ("select", "blocked-copy"),
                          ("select", "blocked-cut"), ("replace", "erase")]:
        assert frames[before] == frames[after], (folder, before, after)
    widths = [frames[k]["text_pt"][2] for k in ("letter", "word", "third", "fourth", "shorten", "paste")]
    assert all(b > a+3 for a, b in zip(widths, widths[1:])), widths
    forward, backward = (frames[k]["selection_pt"] for k in ("extend-word", "select-word"))
    assert 2 <= backward[0]-forward[0] <= 6 and abs(backward[1]-forward[1]) <= 1, (forward, backward)
    return frames


def error(left, right):
    return max((abs(a-b) for a, b in zip(left, right, strict=True)), default=0)


def compare(native, trial):
    def maximum(field):
        return max(error(native[name][field], trial[name][field]) for name in native)
    ring, selection, text = map(maximum, ("ring_pt", "selection_pt", "text_pt"))
    mask = max((error(a, b) for name in native
                for a, b in zip(native[name]["mask_pt"], trial[name]["mask_pt"], strict=True)), default=None)
    assert mask is None or mask <= 1.5, mask
    assert ring <= 1.5, ring
    if native.keys() == TYPOGRAPHY.keys():
        signed = {key: trial[key]["selection_pt"][1] - native[key]["selection_pt"][1] for key in SAMPLES}
        return dict(states=len(native), max_ring_edge_error_pt=ring, max_selection_edge_error_pt=selection,
                    max_text_edge_error_pt=text, right_edge_delta_pt=signed,
                    mean_absolute_delta_pt=sum(map(abs, signed.values()))/len(signed))
    assert selection <= 1.5 and text <= 2, (selection, text)
    return dict(states=len(native), max_ring_edge_error_pt=ring, max_mask_edge_error_pt=mask,
                max_selection_edge_error_pt=selection, max_text_edge_error_pt=text)


def mac(root, theme, states=STATES):
    folder = root/theme
    conditions = json.loads((folder/"swiftui/conditions.json").read_text())
    assert conditions["scale"] == 2 and conditions["keyWindow"]
    assert conditions["appearance"] == ("NSAppearanceNameDarkAqua" if theme == "dark" else "NSAppearanceNameAqua")
    assert not any(conditions[k] for k in ("increaseContrast", "reduceTransparency", "reduceMotion"))
    windows = json.loads((folder/"gpui/conditions.json").read_text())
    for state in states:
        window = windows[state+".png"]
        assert window["applicationActive"] and window["mainWindow"]
        assert all(window[k] == v for k, v in conditions.items())
    native = inspect(folder/"swiftui", 2, theme, states=states)
    gpui = inspect(folder/"gpui", 2, theme, True, states)
    return dict(os=conditions["os"], swiftui=native, gpui=gpui, score=compare(native, gpui))


def check_accessibility(folder, states=STATES):
    tree = json.loads((folder/"accessibility.json").read_text())
    expected = {**states, **ACTIONS} if states is STATES else states
    assert set(tree) == set(expected), folder
    for name, (value, _, focus, selection, _, _) in expected.items():
        assert set(tree[name]) == {"name", "password"}, (folder, name)
        for field, role in (("name", "entry"), ("password", "password text")):
            row = tree[name][field]
            assert row["role"] == role and row["label_matches"] is True, (folder, name, field)
            assert row["focused"] is (field == focus), (folder, name, field)
        password = tree[name]["password"]
        assert set(password) == {"role", "label_matches", "focused", "text_interface"}
        assert password["text_interface"] is False, (folder, name)
        plain = tree[name]["name"]
        assert plain["text_interface"] is True and plain["value"] == value, (folder, name)
        # Even during password edits the unfocused entry still contains lakek.
        if focus == "password":
            selection = "5+0"
        start, length = map(int, selection.split("+"))
        end = start + length
        assert plain["selections"] == ([[start, end]] if length else []), (folder, name)
        caret = start if name in ("left", "pair", "copy", "select-word", "drag-left") else end
        assert plain["caret"] == caret, (folder, name, caret)
    return dict(matched_roles_labels_and_focus=len(states), matched_plain_text_and_selection=len(tree),
                text_interface_states={field: sum(tree[name][field]["text_interface"] for name in states)
                                       for field in ("name", "password")})


def check_actions(folder, scale, theme, frames):
    selected, caret = [read(folder/(step+".png"), scale) for step in ACTIONS]
    first = measure(selected, scale, theme, "ax-select")["selection_pt"]
    restored = measure(caret, scale, theme, "ax-caret")
    # The first selected word must end where forward extension starts.
    left, right = frames["extend-word"]["selection_pt"]
    assert error(first, [62, left]) <= 1, (folder, first)
    assert restored == frames["two-words"], folder
    strip = caret[74*scale:93*scale, 60*scale:152*scale]
    blue = (strip[:, :, 2]-strip[:, :, 0] > 120) & (strip[:, :, 0] < 90)
    cols = np.flatnonzero(blue.sum(axis=0) > 11*scale)
    assert cols.size and cols.size <= 2*scale, folder
    x = float(60+cols[0]/scale)
    assert abs(x-right) <= 1, (folder, x, right)
    return dict(first_word_pt=first, restored_caret_pt=x)


def linux(root, theme, reference=REFERENCE, states=STATES):
    native = mac(reference, theme, states)["swiftui"]
    report = {}
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            folder = root/f"{backend}-{scale}"
            run = inspect(folder, scale, theme, states=states)
            device = next(line.split("=", 1)[1].strip() for line in (folder/"vulkan.txt").read_text().splitlines()
                          if "deviceName" in line)
            report[folder.name] = dict(adapter=device, score=compare(native, run), frames=run,
                                       accessibility=check_accessibility(folder, states))
            if states is TYPOGRAPHY:
                family = (folder/"font.txt").read_text().strip()
                assert family == "DejaVu Sans", (folder, family)
                report[folder.name]["resolved_font"] = family
            if states is STATES:
                report[folder.name]["assistive_actions"] = check_actions(folder, scale, theme, run)
    return report


def check_typography(report, baseline):
    assert report.keys() == baseline.keys()
    for key, trial in report.items():
        original = baseline[key]
        assert trial["adapter"] == original["adapter"] and trial["resolved_font"] == original["resolved_font"]
        score, before = trial["score"], original["score"]
        deltas = score["right_edge_delta_pt"]
        old = before["right_edge_delta_pt"]
        assert deltas.keys() == old.keys() == SAMPLES.keys()
        # Check every scale and compositor, including cases that got worse.
        assert sum(abs(deltas[k]) < abs(old[k]) for k in SAMPLES) >= 8, key
        assert score["mean_absolute_delta_pt"] <= before["mean_absolute_delta_pt"] * 0.5, key
        assert score["max_selection_edge_error_pt"] <= 3 and score["max_text_edge_error_pt"] <= 3.5, key


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--linux", choices=("light", "dark"))
    parser.add_argument("--check-recorded", action="store_true")
    which = parser.add_mutually_exclusive_group()
    which.add_argument("--editing", action="store_true")
    which.add_argument("--typography", action="store_true")
    parser.add_argument("--baseline", type=Path, help="Original Linux typography report for this appearance")
    args = parser.parse_args()
    if args.baseline and not (args.linux and args.typography):
        parser.error("--baseline requires --linux and --typography")
    states = TYPOGRAPHY if args.typography else EDITING if args.editing else STATES
    reference = REFERENCE/("typography" if args.typography else "editing" if args.editing else "")
    report = (linux(args.root, args.linux, reference, states) if args.linux else
              {t: mac(args.root, t, states) for t in ("light", "dark")})
    if args.baseline:
        check_typography(report, json.loads(args.baseline.read_text()))
    if args.typography and not args.linux:
        for row in report.values():
            assert row["score"]["max_selection_edge_error_pt"] <= 0.5
            assert row["score"]["max_text_edge_error_pt"] <= 1
    path = args.root/"results.json"
    if args.check_recorded:
        assert report == json.loads(path.read_text()), path
    else:
        path.write_text(json.dumps(report, indent=2)+"\n")
    for label, row in report.items():
        print("Fields", label, row["score"])
