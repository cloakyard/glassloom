#!/usr/bin/env python3
"""Re-read search and nested-wheel evidence from SwiftUI and the Windows client area."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np

SCRIPTS = Path(__file__).resolve().parent
SEARCH = runpy.run_path(str(SCRIPTS / "verify-search.py"))
WHEEL = runpy.run_path(str(SCRIPTS / "verify-wheel-diagonals.py"))
NESTED = WHEEL["study"]
ROOT = SCRIPTS.parent / "evidence/interaction"


def client(folder, title, size, stages):
    rows = json.loads((folder / "observations.json").read_text())["states"]
    assert [r["state"] for r in rows] == list(stages), folder
    assert len({r["window"] for r in rows}) == 1, folder
    assert all(r["title"] == title and r["size"] == size and r["windows"] == 1 and
               r["dpi"] == 96 and r["translation_px"] == [0, 0] for r in rows), folder
    return rows


def access(folder):
    rows = json.loads((folder / "ranges.json").read_text())
    expected = {"focused": ("", 4), "unicode": ("la🌊", 0), "selected": ("la🌊", 0),
                "matches": ("la", 3), "undo": ("la🌊", 0), "prefix": ("la", 3),
                "completed": ("Lake", 1), "dismissed": ("", 4), "refocused": ("", 4)}
    tree = client(folder, "Glass search", [600, 448], ["initial", *expected])
    for state, observation in zip(expected, tree[1:], strict=True):
        row = rows[state]
        value, count = expected[state]
        opened = state != "dismissed"
        assert row["value"] == value and row["selected"] == ("🌊" if state in ("selected", "undo") else ""), state
        if state == "selected":
            assert row["start_utf16"] == 2 and any(r["w"] > 0 and r["h"] > 0 for r in row["rectangles"])
        assert (row["focus"] == "Find places") == opened, state
        controls = observation["automation"]["controls"]
        edit, = [n for n in controls if n["role"] == "Edit" and n["name"] == "Find places"]
        assert edit["value"] == value
        submits = int(state in ("completed", "dismissed", "refocused"))
        assert row["status"] == f"query={value} scope=0 count={count} submits={submits} presented={str(opened).lower()}", state
    # UI Automation focus can move before the scopes and results are repainted.
    # Require the same painted layout as pointer focus and collapse on Escape.
    for stage, painted in (("focused", "focus"), ("refocused", "focus"), ("dismissed", "initial")):
        image = SEARCH["read"](folder / (stage + ".png"), 1)
        SEARCH["measure"](image, 1, painted, False)
    return dict(states=len(expected), unicode_selection=rows["selected"], completed=rows["completed"]["status"],
                dismissal_and_refocus=True)


def search_focus(name, report, frame):
    """Match UI Automation focus and selection to the already measured popup."""
    controls = report["controls"]
    edit, = [n for n in controls if n["role"] == "Edit" and n["name"] == "Find places"]
    assert edit["value"] == SEARCH["STATES"][name], name

    scopes = [n for n in controls if n["role"] == "RadioButton"]
    items = [n for n in controls if n["role"] == "ListItem"]
    opened = name not in SEARCH["CLOSED"]
    assert [n["name"] for n in scopes] == (["All", "Water"] if opened else []), name
    assert [i for i, n in enumerate(scopes) if n["selected"]] == ([frame["painted_scope"]] if opened else []), name
    _, matches, _ = SEARCH["expected"](name, False)
    labels = [SEARCH["PLACES"][i] for i in matches[:frame["visible_suggestions"]]]
    assert [n["name"] for n in items] == labels, name
    highlight = SEARCH["HIGHLIGHT"].get(name)
    assert [i for i, n in enumerate(items) if n["selected"]] == ([] if highlight is None else [highlight]), name

    focused = report["focused"]
    if not opened:
        assert (focused["role"], focused["name"]) == ("Window", "Glass search"), name
    elif highlight is not None:
        assert focused == items[highlight], name
    elif name == "water":
        assert focused == scopes[frame["painted_scope"]], name
    else:
        assert focused == edit, name


def search(folder, theme):
    ref = ROOT / "search" / theme / "swiftui"
    native = SEARCH["inspect"](ref, 2, theme)
    trial = SEARCH["inspect"](folder, 1, theme)
    rows = client(folder, "Glass search", [600, 448], SEARCH["STATES"])
    for name, row in zip(SEARCH["STATES"], rows, strict=True):
        search_focus(name, row["automation"], trial["frames"][name])
    return dict(score=SEARCH["compare"](native, trial), **trial, access=access(folder / "access"))


def scroll(folder, page, theme):
    ref = ROOT / "scroll-glass/regular-rim/mac/notches" / page / theme / "forward/swiftui"
    plan = NESTED["PLAN"]["notches"]
    stages = ["start", *(s["stage"] for s in plan)]
    client(folder, "Glass scroll views", [520, 352], stages)
    info = json.loads((folder / "input.json").read_text())
    assert info["page"] == page and info["lines"] > 0 and info["chars"] > 0
    native, _, _ = NESTED["measure"](ref, theme, plan, app="swiftui", page=page, compact=True)
    read = NESTED["SCROLL"]["read_image"]
    actual, optics = {}, {}
    first = read(folder / "start.png", 1)
    for stage in stages:
        frame = read(folder / (stage + ".png"), 1)
        pos = NESTED["offsets"](frame, 1, page)
        actual[stage] = pos
        still = ref / (stage + ".png")
        if still.exists() and pos == native[stage]:
            optics[stage] = WHEEL["lens_error"](read(still, 2), frame, 1)
        if stage == stages[-1]:
            np.testing.assert_array_equal(first[20:-20, 20:-20], frame[20:-20, 20:-20])
    # A notch may have a different travel distance on each OS. Verify its recipient,
    # sign, clamping and handoff using the measured travel on each Windows axis.
    index = {"h": 2, "v": 1}
    main = page[0]
    cross = "v" if main == "h" else "h"
    gain = {main: actual["inner-first"][index[main]], cross: actual["rail-first"][index[cross]]}
    assert all(0 < d < 80 for d in gain.values()), gain
    position = [0, 0, 0]
    assert actual["start"] == position
    for step, event in zip(plan, info["events"], strict=True):
        stage, x, dx, dy = (step[k] for k in ("stage", "x", "dx", "dy"))
        if page == "horizontal":
            x, dx, dy = {100: 330, 330: 100}.get(x, x), dy, dx
        axis = "h" if dx else "v"
        assert event == dict(stage=stage, x=x, y=163, axis=axis, delta=120 if dx < 0 or dy > 0 else -120)
        distance = gain[axis] * (1 if dx + dy < 0 else -1)
        child = {100: 1, 330: 2}.get(x)
        def bounded(i):
            return min(60 if i == 0 else 80, max(0, position[i] + distance))
        if child == index[axis] and bounded(child) != position[child]:
            position[child] = bounded(child)
        elif axis == main:
            position[0] = bounded(0)
        assert actual[stage] == position, (stage, actual[stage], position)
    assert "start" in optics and "rail-home" in optics and position == [0, 0, 0]
    different = [s for s in stages if actual[s] != native[s]]
    if info["lines"] == info["chars"] == 3:
        assert gain == {"v": 78, "h": 78} and not different, (gain, different)
    return dict(page=page, steps=len(plan), wheel_lines=info["lines"], wheel_chars=info["chars"],
                points_per_detent=gain, positions_pt=actual, swiftui_positions_pt=native,
                different_positions=different, regular_glass_error=optics)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("theme", choices=("light", "dark"))
    parser.add_argument("--capture", type=Path, help="root of a native Windows workflow artifact")
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    for study in ("search", "scroll-vertical", "scroll-horizontal"):
        if study == "search":
            folder = ROOT / "search/windows" / args.theme
        else:
            page = study.split("-")[1]
            folder = ROOT / "scroll-glass/windows" / page / args.theme
        if args.capture:
            folder = args.capture / f"{study}-{args.theme}"
        data = search(folder, args.theme) if study == "search" else scroll(folder, page, args.theme)
        path = folder / "results.json"
        if args.check_recorded:
            assert json.loads(path.read_text()) == data, path
        else:
            path.write_text(json.dumps(data, indent=2) + "\n")
        print(study, args.theme, data.get("score") or data["points_per_detent"])
