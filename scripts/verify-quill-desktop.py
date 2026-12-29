#!/usr/bin/env python3
"""Inspect synthetic rich text, editing commands and field shapes in mounted Quill."""
import argparse
from functools import lru_cache
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy

import numpy as np
from PIL import Image
from studio_editor import NATIVE as NATIVE_STEPS, title_bounds

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/verification/text-editor/desktop"


def plan():
    steps = []
    for line in (ROOT / "ports/quill.steps").read_text().splitlines():
        name, title, scale, action = line.split(":")
        assert title == "Quill" and scale == "1"
        if name in {"wheel", "backwheel"}:
            continue  # The shared hidden host has no wheel input.
        action = {"tab": "Tab", "shift-tab": "shift-Tab"}.get(action, action)
        if action.startswith("up,"):
            action = "release"
        steps.append(f"{name} {action.replace('down,', 'hold,').replace(',', ' ')}".strip())
        if name == "plain":
            steps.extend(["style ctrl-u", "richCopy ctrl-c", "bottom ctrl-end", "richPaste ctrl-v",
                          "pastedRun shift-left", "undoPaste ctrl-z", "undoStyle ctrl-z"])
        if name == "frost":
            steps.extend(["retarget 98 352", "queryselect ctrl-a"])
    steps.extend([
        "editorAll ctrl-a", "shore edit shore", "all ctrl-a", "under ctrl-u", "off ctrl-u",
        "hill edit hill", "replaceField 247 352", "fieldAll ctrl-a", "fieldName edit shore",
        "fieldEnd end", "fieldType x", "fieldUndo ctrl-z", "fieldRedo ctrl-shift-z",
        "leaveField 36 126", "lastReset 570 408",
    ])
    return [dict(mode="quill", width=640, height=488, quill=True, steps=steps)]


def inputs():
    result = []
    position = None
    for step in plan()[0]["steps"]:
        name, *args = step.replace("Tab", "tab").replace("ctrl-", "cmd-").split()
        if args[:1] in (["hold"], ["move"]):
            position = args[1:]
        if args == ["release"]:
            args.extend(position)
        if args[:1] == ["edit"]:
            args[0] = "type"
        if args in (["x"], ["y"], ["z"]):
            args.insert(0, "type")
        result.append(":".join([name, *args]))
    return "\n".join(result)


def capture(out):
    import control_replay

    def launch(_):
        return ["--quill-study"], dict(os.environ, GLASS_TRACE_FIXTURE="1", GLASS_REPLAY_TEXT_PEERS="1")

    def observe(lines, frames):
        snapshots = []
        last = None
        for line in lines:
            if line.startswith("quill state "):
                last = json.loads(line.removeprefix("quill state "))
            if line == "quill observed":
                assert last is not None
                snapshots.append(last)
        for frame, state in zip(frames, snapshots, strict=True):
            frame["state"] = state

    control_replay.capture(out, "quill", inputs(), extra=("note.txt", "report.rs"),
                           launch=launch, observe=observe)



MODEL = runpy.run_path(str(ROOT / "scripts/verify-quill.py"))
STEPS = [line.split()[0] for line in plan()[0]["steps"]]
NOTE = MODEL["NOTE"]
NATIVE = ROOT / "evidence/interaction/quill/mac/swiftui"
CATALOG = ROOT / "evidence/interaction/apple-27/catalog/0.3/sequence"
COMMANDS = ["Bold", "Italic", "Underline", "Plain", "Left", "Center", "Right"]
FIELDS = ["Notes", "Find", "Replace with"]


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def corner_radii(mask, scale):
    """Fit a circular arc to the first visible pixel of each corner."""
    half = mask.shape[0] // 2
    radii = np.arange(0, half / scale + .01, .25)
    y = (np.arange(half) + .5) / scale
    x = radii[:, None]
    model = x - np.sqrt(x*x - np.maximum(0, x-y)**2)
    measured = []
    for flip in (mask, mask[::-1]):
        for corner in (flip, flip[:, ::-1]):
            border = corner[:half, :mask.shape[1] // 2]
            assert border.any(axis=1).all()
            offsets = border.argmax(axis=1) / scale
            loss = ((model - offsets)**2).sum(axis=1)
            measured.append(float(radii[loss.argmin()]))
    return measured


def outline(frame, scale, capsule):
    # Outer focus ring and unfocused replacement field in the same frame.
    r, g, b = np.moveaxis(frame[337*scale:367*scale, 28*scale:164*scale].astype(np.int16), 2, 0)
    ring = (b-r > 72) & (b-g > 20)
    assert 5*scale <= ring[:, 68*scale].sum() <= 7*scale
    area = frame[338*scale:366*scale, 179*scale:309*scale].astype(np.int16)
    background = (area[0] + area[-1]) // 2
    field = abs(area[2*scale:-2*scale] - background).max(2) > 9
    # Repeat SwiftUI's center and top-left test at the field's scale.
    height, width = field.shape
    assert field[height // 2, width // 2]
    assert field[round(.05 * height), round(.16 * height)] == (not capsule)
    return dict(ring=corner_radii(ring, scale), field=corner_radii(field, scale))


def references():
    results = {}
    for device in ("iPhone", "iPad"):
        data = read(CATALOG / f"{device}.json")
        images = read(CATALOG / f"{device}-states.json")["attempts"][0]["compared"]
        for theme in ("light", "dark"):
            mode = data["modes"][theme]
            for test, control in [("testEditing", "TextEditor"), ("testEditingCommands", "TextEditingCommands"),
                                  ("testTextCommands", "TextFormattingCommands"),
                                  ("testInputBorder", "TextInputBorderShape")]:
                assert control in data["plan"][test]["targets"]
                assert mode["status"] == 0 and mode["tests"][test] == "Passed"
                condition = mode["conditions"][test]
                assert condition["os"].startswith("Version 27.") and condition["appearance"] == theme
                assert not any(condition[k] for k in ("reduceMotion", "reduceTransparency", "increaseContrast"))
            # Sample the same 240 x 100 pt shape as testInputBorder. The
            # top corner moves but the middle of the shape stays filled.
            scale = condition["scale"]
            corners, radii = {}, {}
            for shape in ("Capsule", "Rounded"):
                shot, = [r for r in images if r["appearance"] == theme and
                         r["state"] == f"testInputBorder {shape} input.png"]
                path = ARCHIVE / "swiftui" / f"{device}-{theme}-{shape}.png"
                assert sha256(path.read_bytes()).hexdigest() == shot["pngSHA256"][0]
                rgb = MODEL["rgb"](path)
                h, w = rgb.shape[:2]
                assert (h, w) == (condition["height"] * scale, condition["width"] * scale)
                x = w // 2 - 120 * scale
                y = h // 2 - (36 if device == "iPhone" else 44) * scale
                assert rgb[y+50*scale, x+120*scale].min() > 250
                corners[shape] = int(rgb[y+5*scale, x+16*scale].max())
                mask = rgb[y:y+100*scale, x:x+240*scale].min(2) > 127
                radii[shape] = corner_radii(mask, scale)
            assert all(48 <= r <= 50 for r in radii["Capsule"])
            assert all(17 <= r <= 21 for r in radii["Rounded"])
            assert corners["Capsule"] < 5 and corners["Rounded"] > 250
            results[f"{device}/{theme}"] = dict(os=condition["os"], input=data["input"], cornerPeak=corners,
                                                     fittedRadiusPt=radii)
    return results


def commands(state):
    # Independently derive checkboxes from the selected bytes. Unstyled
    # gaps count as plain text even when sandwiched between two styled runs.
    text = state["text"].encode("utf-16-le")
    a, b = [len(text[:2*i].decode("utf-16-le").encode()) for i in state["selection"]]
    bits = [(False, False, False)] * len(state["text"].encode())
    for lo, hi, bold, italic, underline in state["spans"]:
        assert 0 <= lo < hi <= len(bits)
        bits[lo:hi] = [(bold, italic, underline)] * (hi - lo)
    selected = [(*v, not any(v)) for v in bits[a:b]]

    def check(index):
        enabled = sum(v[index] for v in selected)
        return "Off" if not enabled else "On" if enabled == len(selected) else "Mixed"

    return [check(i) for i in range(4)]


def check_document(states):
    records = []
    for step, state in states.items():
        align = step if step in ("right", "center") else "left"
        expected = commands(state) + ["On" if k.lower() == align else "Off" for k in COMMANDS[4:]]
        assert state["states"] == expected, (step, state["states"], expected)
        if step in MODEL["STEPS"]:
            spans = "".join(f"{a}-{b}:{int(bold)}{int(italic)}{int(line)},"
                            for a, b, bold, italic, line in state["spans"])
            records.append((step, *state["selection"], *[str(int(v)) for v in state["history"]],
                            align, spans, state["text"].encode().hex()))
            continue
        line = [0, 19, False, False, True]
        end = len(NOTE.encode())
        styled = [line, [end, end + 19, False, False, True]]
        text, selection, spans, history = NOTE, [0, 19], [line], [True, False]
        if step == "bottom":
            selection = [303, 303]
        elif step in {"richPaste", "pastedRun"}:
            text, spans = NOTE + NOTE[:19], styled
            selection = [322, 322] if step == "richPaste" else [321, 322]
        elif step in {"undoPaste", "undoStyle"}:
            history = [True, True]
            if step == "undoPaste":
                selection = [303, 303]
            else:
                spans = []
        elif step in {"retarget", "queryselect"}:
            selection, spans, history = states["wrapselect"]["selection"], [], [False, True]
        elif step == "editorAll":
            selection, spans, history = [0, 303], [], [False, False]
        elif step in {"shore", "all", "under", "off"}:
            text = "shore"
            selection = [5, 5] if step == "shore" else [0, 5]
            spans = [[0, 5, False, False, True]] if step == "under" else []
        elif step == "lastReset":
            selection, spans, history = [0, 0], [], [False, False]
        elif step not in {"style", "richCopy"}:
            text, selection, spans = "hill", [0, 0] if step == "leaveField" else [4, 4], []
        for key, value in dict(text=text, selection=selection, spans=spans, history=history).items():
            assert state[key] == value, (step, key, state[key], value)
    MODEL["check_records"](records, mounted=True)
    native = read(NATIVE / "conditions.json")
    assert set(native["states"]) == set(NATIVE_STEPS)
    for step, value in native["states"].items():
        assert value == {k: states[step][k] for k in ("selection", "text")}, step


def check_fields(step, state, host):
    def until(*changes):
        return MODEL["changes_at"](STEPS, step, *changes)

    focus = until(("start", "Notes"), ("find", "Find"), ("replacebox", "Replace with"),
                  ("backfield", "Find"), ("finish", "Notes"), ("replaceField", "Replace with"),
                  ("leaveField", "Notes"))
    assert state["focus"] == focus, (step, state["focus"])
    assert state["shape"] == until(("start", 1), ("square", 0), ("round", 1), ("capsule", 2), ("finish", 1))
    assert state["strength"] == until(("start", .5), ("clear", 0), ("frost", 1), ("finish", .5))
    find, replace = state["fields"]
    target = until(("start", "Gold"), ("fieldName", "shore"), ("fieldType", "shorex"),
                   ("fieldUndo", "shore"), ("fieldRedo", "shorex"), ("lastReset", "Gold"))
    assert (find[0], replace[0]) == ("z" if step == "nomatch" else "Blue", target), step
    for field in (find, replace):
        assert 0 <= field[1] <= field[2] <= len(field[0]), (step, field)
    # On X11 a deferred select-all can follow the focus notification.
    if step in {"square", "round", "capsule", "clear", "frost", "queryselect", "queryundo"}:
        assert find[1:] == [0, 4], step
    if step == "fieldAll" or (step == "replacebox" and host == "mac"):
        assert replace[1:] == [0, 4], step
    if step in {"fieldName", "fieldEnd", "fieldType", "fieldUndo", "fieldRedo", "leaveField"}:
        assert replace[1:] == [len(target)] * 2, step


def check_peers(step, state, items, host):
    mac = host == "mac"
    name = "label" if mac else "name"
    peers = {p[name]: p for p in items}
    assert [p[name] for p in items if p.get("focused")] == [state["focus"]], (step, host)
    for label in COMMANDS + FIELDS + ["Undo", "Redo"]:
        assert sum(p[name] == label for p in items) == 1, (step, label)
    assert [peers[k]["enabled"] for k in ("Undo", "Redo")] == state["history"], (step, host)
    for i, key in enumerate(COMMANDS):
        peer = peers[key]
        assert peer["enabled"] == (i >= 4 or state["selection"][0] != state["selection"][1]), (step, key)
        if mac:
            assert peer["role"] == "AXCheckBox"
            assert peer["value"] == ["Off", "On", "Mixed"].index(state["states"][i]), (step, key)
        else:
            assert peer["role"] == ("Button" if host == "windows" else "toggle button")
            assert peer["selected"] == (state["states"][i] == "On"), (step, key)
    bounds = []
    fields = [[state["text"], *state["selection"]], *state["fields"]]
    for k, (value, a, b) in zip(FIELDS, fields, strict=True):
        peer = peers[k]
        assert peer["enabled"] and peer["value"] == value, (step, k)
        if mac:
            assert peer["role"] == ("AXTextArea" if k == "Notes" else "AXTextField")
            assert peer["selection"] == [a, b], (step, k)
        else:
            assert peer["role"] == ("Edit" if host == "windows" else "entry")
        x, y, w, h = peer["frame" if mac else "bounds"]
        assert 0 <= x < x+w <= 640 and 0 <= y < y+h <= 488, (step, k)
        bounds.append([x, y, w, h])
    return bounds



def difference(frame, scale, a, b, box):
    x, y, right, bottom = [i*scale for i in box]
    one, two = [frame(n)[y:bottom, x:right].astype(np.int16) for n in (a, b)]
    return float((abs(one-two).max(2) > 12).sum()) / scale**2


def italic_area(frame, scale):
    area = difference(frame, scale, "uniform", "italic", (34, 116, 156, 156))
    assert area > 100, ("italic", area)
    return area


def contrast(image, scale):
    # First and last percentiles include the actual antialiasing and plate.
    crops = dict(heading=(24,15,132,36), title=(37,118,100,134),
                 paragraph=(36,240,575,253), find=(39,344,72,360),
                 replace=(187,344,220,360), search=(462,345,520,360),
                 reset=(546,401,594,415), footer=(25,454,76,471))
    result = {}
    for label, (x, y, right, bottom) in crops.items():
        rgb = image[y*scale:bottom*scale, x*scale:right*scale] / 255.
        linear = np.where(rgb <= .04045, rgb/12.92, ((rgb + .055)/1.055)**2.4)
        lum = linear @ np.array([.2126, .7152, .0722])
        lo, hi = np.percentile(lum, [1, 99])
        result[label] = round(float((hi + .05)/(lo + .05)), 2)
    return result


def paint(frame, scale, dark):
    document = (34, 116, 596, 316)
    title = (34, 116, 156, 156)
    field = (25, 332, 166, 370)
    replacement = (177, 332, 313, 370)
    metrics = dict(italic=italic_area(frame, scale))
    for name, box, a, b, minimum in [
        ("bold", title, "title", "bold", 100),
        ("extendBold", title, "mixed", "uniform", 80),
        ("underline", title, "italic", "underline", 40),
        ("newline", document, "lineend", "newline", 2000),
        ("typing", title, "typex", "typexy", 35),
        ("replace", document, "previous", "replace", 100),
        ("drag", document, "press", "drag", 1200),
        ("emoji", document, "grapheme", "removeemoji", 100),
        ("crossWrap", (34, 232, 605, 278), "wrapend", "wrapnext", 10),
        ("editorGlass", document, "clear", "frost", 1800),
        ("findGlass", field, "clear", "frost", 25),
        ("replacementGlass", replacement, "clear", "frost", 20),
        ("pasted", document, "bottom", "richPaste", 200),
        ("selectionUnderline", title, "all", "under", 15),
        ("replaceSelection", title, "off", "hill", 200),
        ("fieldUndo", replacement, "fieldType", "fieldUndo", 15),
        ("fieldRedo", replacement, "fieldUndo", "fieldRedo", 15),
    ]:
        value = difference(frame, scale, a, b, box)
        assert value > minimum, (name, value)
        metrics[name] = value
    for a, b in [("square", "round"), ("round", "capsule")]:
        for label, x in [("find", 24), ("replace", 172)]:
            # Both end caps must change. A caret or a label alone cannot qualify.
            ends = [difference(frame, scale, a, b, (x+i, 333, x+i+16, 371)) for i in (0, 130)]
            assert min(ends) > 10, (a, b, label, ends)
            metrics[f"{label}-{b}"] = ends
    for a, b in [("mixed", "undoformat"), ("uniform", "redoformat"), ("underline", "left"),
                 ("newline", "undotype"), ("typexy", "redotype"), ("typexy", "paste"),
                 ("drag", "release"), ("grapheme", "undoemoji"), ("start", "finish"),
                 ("all", "off"), ("start", "lastReset")]:
        value = difference(frame, scale, a, b, document)
        assert value < 15, (a, b, value)
    ink = {}
    for step in ("left", "center", "right"):
        line = frame(step)[116*scale:136*scale, 34*scale:596*scale]
        _, x = np.where(line.min(2) > 185 if dark else line.max(2) < 150)
        assert x.size > 80 * scale**2, (step, x.size)
        ink[step] = float(x.min()) / scale
    assert ink["left"] < 10 and 225 < ink["center"] < 265 and ink["right"] > 450, ink
    bounds = title_bounds(*(frame(k)[108*scale:324*scale, 24*scale:616*scale]
                            for k in ("start", "title")), scale)
    shapes = {}
    for step, expected in [("square", 0), ("round", 6), ("capsule", 12), ("clear", 12), ("frost", 12)]:
        values = outline(frame(step), scale, expected == 12)
        for shape, target in [("ring", expected + 3), ("field", expected)]:
            assert all(abs(r - target) <= 1.5 for r in values[shape]), (step, shape, values)
        shapes[step] = values
    scores = contrast(frame("start"), scale)
    assert min(scores.values()) >= 4.5, scores
    return dict(changedAreaPt2=metrics, firstGlyphXPt=ink, titleBoundsPt=bounds,
                fittedRadiusPt=shapes, contrast=scores)


def grade(folder, host):
    rows = read(folder / "states.json")
    mac = host == "mac"
    dark = mac and folder.name == "dark"
    scale = 2 if mac else 1
    assert [r["step"] for r in rows] == STEPS
    valid_images = {name + ".png" for name in STEPS}
    states = {row["step"]: row["state" if mac else "status"] for row in rows}
    check_document(states)
    images = {}
    fields = {}
    for row in rows:
        step = row["step"]
        if mac:
            assert row["appearance"].lower() == folder.name and row["scale"] == 2
            assert not row["contrast"] and not row["reduced"] and row["device"]
        state = states[step]
        check_fields(step, state, host)
        bounds = check_peers(step, state, row["ax" if mac else "peers"], host)
        if step in {"square", "round", "capsule"}:
            fields[step] = bounds[1:]
        image = row.get("image", step + ".png")
        assert image in valid_images
        with Image.open(folder / image) as frame:
            assert frame.size == (640 * scale, 488 * scale)
        images[step] = folder / image

    @lru_cache(maxsize=8)
    def load(name):
        return MODEL["rgb"](images[name])

    assert fields["square"] == fields["round"] == fields["capsule"]
    return dict(states=len(rows), scale=scale, swiftUIQuillMatches=len(NATIVE_STEPS),
                fieldBoundsPt=fields["capsule"], secondVisualLineUTF16=states["wrapselect"]["selection"],
                **paint(load, scale, dark))


def verify(root):
    before = contrast(MODEL["rgb"](root / "before-dark-start.png"), 2)
    assert max(v for k, v in before.items() if k not in {"heading", "footer"}) < 3
    native = read(NATIVE / "conditions.json")
    report = dict(swiftUI=references(), priorDarkContrast=before, quill=dict(os=native["os"], states=list(NATIVE_STEPS),
                  titleBoundsPt=title_bounds(*(MODEL["rgb"](NATIVE / f"{k}.png") for k in ("start", "title")))))
    for theme in ("light", "dark"):
        report[f"mac/{theme}"] = grade(root / "mac" / theme, "mac")
    for host in ("windows", "ubuntu"):
        details = read(root / host / "host.json")
        if host == "windows":
            assert details["os"] == "Windows 11" and details["build"] and details["dpi"] == 96
        else:
            assert details["os"].startswith("Ubuntu") and details["machine"] == "aarch64"
            assert details["backend"] == "x11" and details["scale"] == 1
        report[host] = grade(root / host / "quill", host)
    return report


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions to check captures.")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--plan", type=Path)
    group.add_argument("--mac", type=Path)
    group.add_argument("--captures", type=Path, default=ARCHIVE)
    args = parser.parse_args()
    if args.plan:
        args.plan.write_text(json.dumps(plan(), indent=2) + "\n")
    elif args.mac:
        capture(args.mac.resolve())
    else:
        print(json.dumps(verify(args.captures), indent=2))
