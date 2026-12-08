#!/usr/bin/env python3
"""Grade settled search pixels independently of the query, scope and submit log."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

REFERENCE = Path(__file__).resolve().parents[1]/"evidence/interaction/search"
STATES = dict(initial="", focus="", first="l", prefix="la", next="la", second="la",
              previous="la", again="la", complete="Lagoon", cancel="", refocus="",
              water="", filtered="l", narrow="la", miss="laz", delete="la", submit="la",
              clear="", dismiss="")
HIGHLIGHT = dict(next=0, second=1, previous=0, again=1)
CLOSED = {"initial", "cancel", "dismiss"}
PLACES = ("Lake", "Lagoon", "Larch", "Pine")


def expected(name, native):
    i = list(STATES).index(name)
    scope = int(i >= list(STATES).index("water"))
    query = STATES[name]
    rows = [j for j, item in enumerate(PLACES[:2 if scope else 4]) if query.lower() in item.lower()]
    # SwiftUI delivered a second callback for keyboard completion. Glassloom
    # intentionally publishes a single event per non-repeated Return.
    submits = int(i >= list(STATES).index("complete"))*(1+native) + int(i >= list(STATES).index("submit"))
    return scope, rows, submits


def read(path, scale, metal=False, native=False):
    with Image.open(path) as im:
        height = 412 if native and path.stem in CLOSED else 448
        y = 32*scale if metal else 0
        assert im.width == 600*scale and im.height-y in (height*scale, (height+int(metal))*scale), path
        return np.asarray(im.convert("RGB"), dtype=np.int16)[y:y+height*scale]


def measure(a, s, name, native):
    scope, rows, _ = expected(name, native)
    opened = name not in CLOSED
    ring = a[6*s, 400*s:500*s]
    assert (np.median(ring[:, 2]-ring[:, 0]) > 60) == opened, (name, "focus")
    # Sample the ends of both pills, outside their lettering.
    levels = [int(np.median(a[68*s:72*s, x*s:(x+2)*s])) for x in (12, 86, 125)]
    selected = [i for i in range(2) if abs(levels[i]-levels[2]) > 15]
    assert len(selected) == int(opened), (name, levels)
    if opened and not native:
        assert selected == [scope], (name, levels, scope)
    # Each marker has an independent color, so a stale row cannot pass by count alone.
    markers = a[80*s:, 20*s:68*s]
    mask = np.ptp(markers, axis=2) > 70
    ys = np.flatnonzero(mask.sum(axis=1) >= 18*s)
    bands = np.split(ys, np.flatnonzero(np.diff(ys) > 1)+1) if len(ys) else []
    assert len(bands) == len(rows), (name, len(bands), rows)
    centers = []
    for j, (index, band) in enumerate(zip(rows, bands)):
        mid = (band[0]+band[-1])//2
        r, g, b = markers[mid, 20*s]
        assert [g-r > 75 and b-r > 75, r-b > 120, b-g > 110, g-r > 70 and g-b > 60][index], (name, index, r, g, b)
        center = float(80+(band[0]+band[-1]+1)/(2*s))
        assert abs(center-(102+36*opened+52*j)) <= 1 and abs(len(band)/s-32) <= 1, (name, center)
        centers.append(center)
    popup = a[48*s:132*s, 300*s:]
    blue = popup[:, :, 2]-popup[:, :, 0] > 100
    y = np.flatnonzero(blue.sum(axis=1) >= 220*s)
    highlight = None
    if name in HIGHLIGHT:
        assert len(y) >= 22*s, (name, "missing highlight")
        highlight = float(48+(y[0]+y[-1]+1)/(2*s))
        assert abs(highlight-(64+24*HIGHLIGHT[name])) <= 1, (name, highlight)
    else:
        assert not len(y), (name, "unexpected highlight")
    # Inspect unselected options too, including dismissal after submit.
    options = []
    for i in range(3):
        cy = 64+i*24
        ink = a[(cy-5)*s:(cy+5)*s, 316*s:382*s].mean(axis=2)
        if np.ptp(np.percentile(ink, [2, 98])) > 85:
            options.append(i)
    wanted = len(rows) if name in {"first", "prefix", "filtered", "narrow", "delete", *HIGHLIGHT} else 0
    assert options == list(range(wanted)), (name, options, wanted)
    empty = []
    if name == "miss":
        panel = a[150*s:380*s, 50*s:-50*s].mean(axis=2)
        y = np.flatnonzero((abs(panel-panel[0, 0]) > 35).any(axis=1))
        bands = np.split(y, np.flatnonzero(np.diff(y) > 1)+1)
        assert len(bands) == 3, (name, "expected icon, title and description")
        for band in bands:
            empty.extend([float(150+band[0]/s), float(150+(band[-1]+1)/s)])
    return dict(row_centers_pt=centers, highlight_pt=highlight, visible_suggestions=wanted,
                painted_scope=selected[0] if opened else None, empty_edges_pt=empty)


def inspect(folder, scale, theme, metal=False):
    native = folder.name == "swiftui"
    lines = (folder/"states.txt").read_text().splitlines()
    frames = {}
    for (name, query), actual in zip(STATES.items(), lines, strict=True):
        scope, rows, submits = expected(name, native)
        opened = str(name not in CLOSED).lower()
        status = f"{name} query={query} scope={scope} count={len(rows)} submits={submits} presented={opened}"
        assert actual == status, (folder, actual, status)
        a = read(folder/(name+".png"), scale, metal, native)
        assert (a[150*scale, 260*scale, 0] < 100) == (theme == "dark")
        frames[name] = measure(a, scale, name, native)
    return dict(frames=frames, submit_callbacks=submits)


def compare(native, trial):
    def difference(field):
        return max(abs(x-y) for k in STATES for x, y in zip(native["frames"][k][field], trial["frames"][k][field], strict=True))
    rows = difference("row_centers_pt")
    empty = difference("empty_edges_pt")
    highlight = max(abs(native["frames"][k]["highlight_pt"]-trial["frames"][k]["highlight_pt"]) for k in HIGHLIGHT)
    assert rows <= 1 and empty <= 3 and highlight <= 1, (rows, empty, highlight)
    scope = [k for k in STATES if native["frames"][k]["painted_scope"] != trial["frames"][k]["painted_scope"]]
    return dict(query_scope_results_and_focus=len(STATES), max_row_center_error_pt=rows,
                max_highlight_error_pt=highlight, max_empty_vertical_error_pt=empty,
                different_scope_highlights=scope, native_submits=native["submit_callbacks"],
                glassloom_submits=trial["submit_callbacks"])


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
    samples = json.loads((folder/"swiftui/motion.json").read_text())
    for name in ("focus", "cancel", "refocus", "dismiss"):
        seq = [sample for sample in samples if sample["step"] == name]
        assert len(seq) == 40 and all(a["ms"] < b["ms"] for a, b in zip(seq, seq[1:]))
        assert all(sample["height"] == (412 if name in CLOSED else 448)
                   and sample["presented"] == (name not in CLOSED) for sample in seq)
    native = inspect(folder/"swiftui", 2, theme)
    gpui = inspect(folder/"gpui", 2, theme, True)
    return dict(os=conditions["os"], swiftui=native, gpui=gpui, score=compare(native, gpui))


def linux(root, theme, reference=REFERENCE):
    native = mac(reference, theme)["swiftui"]
    report = {}
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            folder = root/f"{backend}-{scale}"
            run = inspect(folder, scale, theme)
            device = next(line.split("=", 1)[1].strip() for line in (folder/"vulkan.txt").read_text().splitlines()
                          if "deviceName" in line)
            report[folder.name] = dict(adapter=device, score=compare(native, run), **run)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--linux", choices=("light", "dark"))
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    report = linux(args.root, args.linux) if args.linux else {t: mac(args.root, t) for t in ("light", "dark")}
    path = args.root/"results.json"
    if args.check_recorded:
        assert report == json.loads(path.read_text()), path
    else:
        path.write_text(json.dumps(report, indent=2)+"\n")
    for label, row in report.items():
        print("Search", label, row["score"])
