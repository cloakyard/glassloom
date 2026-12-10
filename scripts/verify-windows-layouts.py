#!/usr/bin/env python3
"""Compare Windows form geometry, section selection and scrolling with the SwiftUI captures."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/interaction"
FORM = runpy.run_path(str(ROOT / "scripts/verify-forms.py"))
SIDEBAR = runpy.run_path(str(ROOT / "scripts/verify-sidebar.py"))
LABELS = ["", "Inbox", "Saved", "Local", "Recent", "Archive", "Projects", "Design", "Icons", "Notes", "Shared"]
SHORT = {"initial": 1, "saved": 2, "local": 3, "expanded": 3, "recent": 4, "archive": 5, "projects": 6,
         "previous": 5, "recent-again": 4, "local-again": 3, "saved-again": 2, "inbox": 1}


def observations(folder, states, height):
    rows = json.loads((folder / "observations.json").read_text(encoding="utf-8-sig"))["states"]
    assert [r["state"] for r in rows] == list(states) and len({r["window"] for r in rows}) == 1
    assert all(r["dpi"] == 96 and r["windows"] == 1 and r["size"] == [520, height] for r in rows), folder
    return {r["state"]: r["automation"] for r in rows}


def log(folder, prefix):
    return [line.removeprefix(prefix) for line in (folder / "app.log").read_text().splitlines() if line.startswith(prefix)]


def hashes(folder):
    return {p.stem: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.glob("*.png"))}


def form(folder, reference):
    native = FORM["inspect"](reference, 2, "light")
    order = ["wide", "compact", "mirrored", "settings", "tab", "key-off", "key-on", "silent", "silent-late", "enabled", "enabled-late",
             "held-left", "released-left", "held-right", "released-right", "restored"]
    rows = observations(folder, order, 352)
    hits = log(folder, "form hit ")
    assert hits == ["sounds-false", "sounds-true"] * 3 + native["hits"][2:], hits
    images = {s: FORM["read"](folder/(s + ".png"), 1) for s in order}
    geometry = {s: FORM["geometry"](images[s], 1, "light") for s in order[:3]}
    centers = {}
    for state in order[3:-1]:
        on = state not in ("silent", "silent-late", "key-off", "released-left", "held-right")
        controls = [c for c in rows[state]["controls"] if c["name"] == "Play sounds" and c["role"] == "Button"]
        assert len(controls) == 1 and controls[0]["enabled"] and controls[0]["toggle"] == ("On" if on else "Off"), state
        if state in ("tab", "key-on", "key-off"):
            focus = rows[state]["focused"]
            assert focus and (focus["role"], focus["name"]) == ("Button", "Play sounds"), (state, focus)
        if not state.startswith("held-"):
            center, blue = FORM["settings"](images[state], 1)
            assert (blue > 50) == on, (state, blue)
            centers[state] = center
    native_travel = native["thumb_centers_pt"][0] - native["thumb_centers_pt"][1]
    off_states = {"silent-late", "key-off", "released-left"}
    # At 1× the midpoint of a thresholded white span has half-pixel resolution.
    # Keep each actual travel in the report so a one-edge difference remains visible.
    assert all(abs(v - (centers["settings"] - (native_travel if s in off_states else 0))) <= .5
               for s, v in centers.items() if s not in ("silent", "enabled")), centers
    travel = {"keyboard": centers["tab"] - centers["key-off"],
              "click": centers["enabled-late"] - centers["silent-late"],
              "first_click_capture": centers["key-on"] - centers["silent"],
              "drag": centers["enabled"] - centers["released-left"]}
    text = FORM["typography"](images["settings"], 1, "light", centers["settings"] - 36)
    drift = int(abs(images["wide"][8:336] - images["restored"][8:336]).max())
    assert drift == 0, drift
    trial = dict(states=geometry, hits=native["hits"], text=text, restoration_max_rgb=drift,
                 thumb_centers_pt=[centers[s] for s in ("settings", "silent-late", "enabled-late")])
    return dict(score=FORM["compare"](native, trial), states=geometry, thumb_centers=centers,
                travel_pt=travel, text_bounds=text, callbacks=hits)


def tree_state(automation, ids, selected, *, focused):
    controls = automation["controls"]
    items = [c for c in controls if c["role"] == "TreeItem"]
    assert [c["name"] for c in items] == [LABELS[i] for i in ids], (ids, items)
    assert [c["name"] for c in items if c["selected"]] == ([LABELS[selected]] if selected in ids else []), selected
    if focused:
        focus = automation["focused"]
        assert focus and focus["role"] == "Tree", focus
    return [c for c in controls if c["role"] == "Text" and c["name"] in ("Favorites", "Library")]


def sidebar(folder, reference):
    steps = SIDEBAR["STEPS"]
    native = SIDEBAR["inspect"](reference, 2, "light", native=True)
    observations_by_state = observations(folder, steps, 352)
    expected = [line.partition(" ")[2] for line in (reference/"state.txt").read_text().splitlines()
                if not line.startswith("repeat ")]
    assert log(folder, "sidebar ") == expected, folder
    states = {}
    for name, selected in zip(steps, SIDEBAR["SELECTIONS"], strict=True):
        image = SIDEBAR["read"](folder/(name + ".png"), 1)
        state = SIDEBAR["measure"](image, 1, name, selected, "light", count_badge_digits=True)
        headers = tree_state(observations_by_state[name], [i for i in state["rows"] if i], selected, focused=name != "initial")
        assert [c["name"] for c in headers] == ["Favorites", "Library"], (name, headers)
        assert [c["rect"][1] for c in headers] == [i*32 for i, row in enumerate(state["rows"]) if row == 0]
        states[name] = state
    return dict(score=SIDEBAR["compare"](native, {"states": states}), states=states,
                headings=["Favorites", "Library"], selection=SIDEBAR["SELECTIONS"])


def scroll_frame(folder, name, selected, expanded, scale, height):
    image = SIDEBAR["read"](folder/(name + ".png"), scale, height=height)
    strip = image[:, 170*scale]
    bg = np.array([223, 223, 224])
    highlight = np.flatnonzero(np.abs(strip-bg).max(axis=1) > 14)
    assert len(highlight) == 32*scale and np.all(np.diff(highlight) == 1), (folder, name, highlight)
    top = int(highlight[0]) / scale
    color = strip[highlight[len(highlight)//2]]
    assert (np.ptp(color) < 4 if name == "initial" else color[0] < 30 and color[2] > 220), name
    rows = [0, 1, 2, 0, 3, *([4, 5] if expanded else []), 6]
    offset = rows.index(selected)*32 - top
    ys, xs = np.where((image[:,:,0] > 205) & (image[:,:,1] < 78))
    expected_ink = np.zeros(height*scale, dtype=bool)
    for row, identity in enumerate(rows):
        y = row*32 - offset
        start, end = int(max(0, y+10)*scale), int(min(height, y+22)*scale)
        if not identity or end <= start:
            continue
        band = (ys >= start) & (ys < end)
        assert np.any(band), (folder, name, identity)
        x = (43 if identity in (4, 5) else 31)*scale
        left, right = xs[band].min(), xs[band].max()+1
        assert (ys[band].min(), ys[band].max()+1) == (start,end)
        assert x-6*scale <= left < x < right <= x+6*scale
        if end-start >= 6*scale:
            assert (left, right) == (x-6*scale, x+6*scale)
        center = image[(start+end-1)//2, x]
        assert abs(int(center[2])-23*identity) <= 4, (folder, name, identity, center)
        expected_ink[start:end] = True
    assert expected_ink[ys].all(), (name, "marker outside its row")
    return dict(selection=LABELS[selected], offset=offset, highlight_top=top, highlight_bottom=top+32)


def scroll(folder, reference, height):
    native_log = (reference/"state.txt").read_text().splitlines()
    expected = [f"{name} {selected} {int(i >= 3)}" for i, (name, selected) in enumerate(SHORT.items())]
    assert native_log == expected and log(folder, "sidebar ") == [s.partition(" ")[2] for s in expected]
    auto = observations(folder, SHORT, height)
    states = {}
    for i, (name, selected) in enumerate(SHORT.items()):
        native = scroll_frame(reference, name, selected, i >= 3, 2, height)
        win = scroll_frame(folder, name, selected, i >= 3, 1, height)
        ids = [0, 1, 2, 0, 3, *([4, 5] if i >= 3 else []), 6]
        visible = [(j,row) for j,row in enumerate(ids) if (j+1)*32 > win["offset"] and j*32 < win["offset"]+height]
        headers = tree_state(auto[name], [row for _,row in visible if row], selected, focused=i != 0)
        assert [c["name"] for c in headers] == ["Favorites" if j == 0 else "Library" for j,row in visible if not row], name
        assert all(0 <= c["rect"][1] < height and (c["rect"][1] + c["rect"][3]) <= height for c in headers), headers
        states[name] = dict(swiftui=native, windows=win)
    error = max(abs(v["swiftui"]["offset"]-v["windows"]["offset"]) for v in states.values())
    return dict(states=states, max_offset_error=error, viewport_height=height)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=["forms", "sidebar", "sidebar-scroll", "sidebar-scroll-215"])
    parser.add_argument("folder", type=Path, nargs="?")
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    collection = {"sidebar-scroll": "sidebar/scroll", "sidebar-scroll-215": "sidebar/scroll-215"}.get(args.study, args.study)
    archive = ARCHIVE / collection
    reference = archive / "light/swiftui"
    folder = args.folder or archive / "windows/light"
    if args.study == "forms":
        report = form(folder, reference)
    elif args.study == "sidebar":
        report = sidebar(folder, reference)
    else:
        report = scroll(folder, reference, 192 if args.study == "sidebar-scroll" else 215)
        assert report["max_offset_error"] == 0, report["states"]
    report.update(windows_frames=hashes(folder), swiftui_frames=hashes(reference))
    path = folder / "results.json"
    if args.check_recorded:
        assert report == json.loads(path.read_text()), path
    else:
        path.write_text(json.dumps(report, indent=2) + "\n")
    print(args.study, report.get("score", report.get("max_offset_error")))
