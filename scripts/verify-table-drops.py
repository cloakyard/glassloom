#!/usr/bin/env python3
"""Compare guest table redraws with the Mac replay and its SwiftUI references."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def steps():
    for mode, path, limit in [('core', 'reference/interaction/table.steps', 24),
                              ('columns', 'ports/table_columns.steps', 21)]:
        for line in (ROOT / path).read_text().splitlines()[:limit]:
            yield mode + ':' + line
    yield from (ROOT / 'ports/table_drop.steps').read_text().splitlines()


def host(folder, frames):
    """Repeated redraws can publish the same state. Compare every change in order."""
    import runpy

    parse = runpy.run_path(str(ROOT / "ports/table_replay.py"))["read_state"]
    actual, expected, moves = [], [], []
    columns = members = None
    for line in (folder / "app.log").read_text(encoding="utf-8-sig").splitlines():
        if line.startswith("columns "):
            columns = json.loads(line[8:])
        elif line.startswith("members "):
            members = json.loads(line[8:])
        elif line.startswith(("move ", "move_rows ")):
            moves.append(line)
        elif line.startswith("table "):
            state = parse(line)
            key, descending = state.pop("column"), state.pop("descending")
            state.update(columns=columns, members=members, sort=None if key == "manual" else [key, descending])
            if not actual or state != actual[-1]:
                actual.append(state)
    assert actual, folder
    if frames[0]["step"] != "initial":
        expected.append(dict(frames[0]["state"], members=[], selection=0))
    expected.extend(frame["state"] for frame in frames)
    compact = []
    for state in expected:
        state = {key: state[key] for key in actual[0]}
        if not compact or state != compact[-1]:
            compact.append(state)
    assert len(actual) == len(compact), (folder, "model changes", len(actual), len(compact))
    peak = 0
    for i, (state, reference) in enumerate(zip(actual, compact, strict=True)):
        # X11 absolute pointer positions pass through fixed-point conversion.
        widths = zip(state.pop("widths"), reference.pop("widths"), strict=True)
        for width, target in widths:
            peak = max(peak, abs(width - target))
        assert state == reference, (folder, i, state, reference)
    assert peak < .01, (folder, "column width", peak)
    final = frames[-1]["state"]
    if final["moved"]:
        members = final["members"]
        request = f"move {members[0]}" if len(members) == 1 else f"move_rows {members}"
        anchor = final["ids"][final["ids"].index(members[-1]) + 1]
        assert moves == [f"{request} None Some({anchor})"], (folder, moves)
    else:
        assert not moves, (folder, moves)
    return len(actual), round(peak, 6)


def compare_frame(folder, frame, guest, center, linux):
    import numpy as np
    from PIL import Image

    step, model, ax = frame["step"], frame["state"], frame["ax"]
    hint = (folder.name, step)
    assert step == guest["step"], hint
    rows = guest["rows"]
    headers = [c[0] for c in ax["columns"] if c[2]]
    if not linux:
        for row, col in zip(rows[:3], ax["columns"], strict=True):
            assert [row["label"], row["width"], row["top"], row["height"]] == [col[0], col[3], 64, 27], (hint, row)
        rows = rows[3:]
    # Windows keeps keyboard focus on the tree grid when navigating its rows.
    if headers:
        focus = headers[0]
    elif step == "initial":
        focus = "" if linux else "Glass table"
    else:
        focus = "Releases"
        if linux:
            focus = next((item[0] for item in ax["rows"] if item[3]), focus)
    assert guest["focused"] == focus, (hint, "focus", guest["focused"], focus)

    path = folder / f"{step}.png"
    with Image.open(path) as image:
        assert image.size == (560, 328), (hint, image.size)
        rgb = np.asarray(image.convert("RGB"), dtype=np.int16)
    assert abs(rgb[8, 8] - [56, 143, 163]).max() <= 3, (hint, "background", rgb[8, 8])
    edges = 10 + np.cumsum(model["widths"], dtype=int)
    for x in edges:
        assert (abs(rgb[74:81, x-1, 0] - rgb[74:81, x-4, 0]) >= 12).all(), (hint, "divider", x)
    offset = sum(model["widths"][:model["columns"].index("title")])
    expected = np.zeros(328, dtype=bool)
    selected = []
    for row, (i, height, _) in zip(rows, ax["visible"], strict=True):
        name, _, is_selected, *_ = ax["rows"][i]
        y = center + 24*i
        top = max(92, y-12)
        # AT-SPI returns the full row box, UIA exposes the intersection.
        if linux:
            assert (row["top"], row["height"]) == (y-12, 24), (hint, row, y)
        clipped = max(92, row["top"]) if linux else row["top"]
        visible = min(328, row["top"] + row["height"]) - clipped if linux else row["height"]
        assert [row["label"], clipped, visible] == [name, top, height], (hint, row, name, top, height)
        if linux:
            assert row["selected"] == is_selected, (hint, row, is_selected)
        if is_selected:
            selected.append(visible)
            if not headers:
                expected[top:top+int(height)] = True
        # Probe each painted ID in the title column, even after a column permutation.
        key = model["ids"][i]
        x = int(offset) + (44 if key in (14, 15) else 31)
        marker = abs(rgb[:, x] - [242, 46, key*16]).max(axis=1) <= 5
        ink = np.flatnonzero(marker)
        extent = np.arange(max(92, y-6), min(328, y+6))
        assert np.array_equal(ink, extent), (hint, "marker", key, ink, extent)
    if hint == ("escape", "preview"):
        expected[240:242] = True
        assert abs(rgb[240:242, 16:520] - [0, 122, 255]).max() <= 5, (hint, "insertion")
    accent = (rgb[:, 500, 0] < 45) & (rgb[:, 500, 1] > 55) & (rgb[:, 500, 2] > 160)
    assert np.array_equal(accent[92:], expected[92:]), (hint, "selection", np.flatnonzero(accent != expected))
    if step == "drop":
        assert len(selected) == len(model["members"]) and min(selected) == 24, (hint, selected)
        return min(selected)


def grade(folder):
    base = ROOT / "evidence/verification/table-reflow/mac/light"
    native = json.loads((ROOT / "evidence/interaction/table/mac/light/swiftui/states.json").read_text())
    centers = {r["state"]: r["firstCenter"] for r in native}
    scenarios = {}
    for line in steps():
        mode, step, *_ = line.split(":")
        scenarios.setdefault(mode, []).append(step)
    linux = (folder / "host.json").is_file()
    summary = dict(backend="AT-SPI" if linux else "UIA", frames=0, rows=0, host_states=0, max_width_error_pt=0, drops={})
    for mode, sequence in scenarios.items():
        source = folder / mode
        frames = json.loads((base / (mode + ".json")).read_text())["states"]
        states = json.loads((source / "states.json").read_text(encoding="utf-8-sig"))
        assert [f["step"] for f in frames] == sequence
        changes, peak = host(source, frames)
        summary["host_states"] += changes
        summary["max_width_error_pt"] = max(summary["max_width_error_pt"], peak)
        for frame, guest in zip(frames, states, strict=True):
            step = frame["step"]
            center = centers[step] if mode == "core" else 100 if step == "drop" else 109
            height = compare_frame(source, frame, guest, center, linux)
            if height is not None:
                summary["drops"][mode] = height
            summary["frames"] += 1
            summary["rows"] += len(frame["ax"]["visible"])
    assert summary["frames"] == 57 and summary["drops"] == dict(single=24, pair=24, reversed=24)
    return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--steps', type=Path)
    action.add_argument('--captures', type=Path)
    args = parser.parse_args()
    if args.steps:
        args.steps.write_text('\n'.join(steps())+'\n')
    else:
        if not __debug__:
            parser.error("Run without -O to check the frames")
        print(json.dumps(grade(args.captures)))
