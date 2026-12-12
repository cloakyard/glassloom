#!/usr/bin/env python3
"""Check window identity, accessible text, toolbar bounds and independently captured detail pixels."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT/"evidence/interaction/library"
LINUX = ("x11-1", "x11-2", "wayland-1", "wayland-2")
STATES = dict(wide="Lake", next="Lagoon", row="Larch", down="Pine", previous="Larch",
              narrow="Larch", filtered="No selection", tab="No selection", pine="Pine",
              second="Lake", **{"second-changed": "Larch", "restored": "Pine", "wide-again": "Pine"})


def check_linux_focus(states, *, before_label=False):
    expected = {
        "filtered": ("entry", "Find places"),
        "tab": ("tree", "" if before_label else "Places"),
        "pine": ("tree item", "Pine"),
        "restored": ("tree item", "Pine"),
    }
    observed = {s["state"]: (s["focusedRole"], s["focusedName"]) for s in states}
    for step, (role, name) in expected.items():
        assert observed[step] == (role, [name]), (step, observed[step], role, name)


def grade(path, theme, engine, *, require_readback=False):
    info = json.loads((path/"observations.json").read_text())
    states = info["states"]
    assert [s["state"] for s in states] == list(STATES), path
    linux = engine in LINUX
    if linux:
        # Only the original recordings predate the named list and disabled-state fix.
        original_run = require_readback and path.resolve() == ARCHIVE/"linux"/theme/engine
        assert info["backend"] == engine.split("-")[0] and info["appearance"] == theme
        assert "llvmpipe" in (path/"vulkan.txt").read_text()
    else:
        assert info["os"] and not any(info[k] for k in ("reduceTransparency", "increaseContrast", "reduceMotion"))
    readback = path/"readback.json"
    ocr = json.loads(readback.read_text()) if readback.exists() else None
    assert ocr is not None or not require_readback, (path, "missing independent text readback")
    if ocr is not None:
        assert set(ocr) == set(STATES)
    windows = {s["window"] for s in states}
    assert len(windows) == 2, (path, "expected two distinct windows")
    original = states[0]["window"]
    toolbar = {}
    focus = {}
    stale = []
    ink = {}
    disabled_exposed = 0
    for s in states:
        name = s["state"]
        second = name.startswith("second")
        assert s["windows"] == (2 if second else 1) and (s["window"] != original) == second, (path, name, "window identity")
        assert linux or s["active"]
        width, height = s["size"]
        narrow = name in {"narrow", "filtered", "tab", "pine", "restored"}
        assert width == (500 if narrow else 680) and 399 <= height <= 401
        scale = int(s["scale"])
        assert scale == (int(engine[-1]) if linux else 2)
        selection = STATES[name]
        filtered = name in {"filtered", "tab", "pine", "restored", "wide-again"}
        labels = ["Selected: " + selection, "1 place" if filtered else "4 places"]
        positions = []
        for label in labels:
            node, = [t for t in s["text"] if label in t["names"]]
            x, y, w, h = node["rect"]
            assert 0 <= x < x+w <= width+1 and 0 <= y < y+h <= height
            positions.append((x, y))
        assert positions[0][0] == positions[1][0] and positions[0][1] < positions[1][1]

        png = path/(name+".png")
        if ocr is not None:
            assert ocr[name]["sha256"] == sha256(png.read_bytes()).hexdigest(), (png, "readback belongs to another image")
            assert ocr[name]["lines"] == labels, (png, labels, ocr[name]["lines"])
        with Image.open(png) as image:
            assert image.size == (int(width)*scale, int(height)*scale)
            px = np.asarray(image.convert("L"))
        back = int(px[-40*scale, -40*scale])
        valid_background = back > 200 if theme == "light" else 15 <= back < 80
        assert valid_background, (png, theme, back)
        # Observe the ink independently of the accessibility element's width.
        cut = px[72*scale:100*scale, 205*scale:450*scale].astype(int)
        yy, xx = np.where(abs(cut-back) > 55)
        assert len(xx) > 80 * scale**2, (png, "empty detail")
        ink[name] = [round(205+xx.min()/scale, 2), round(72+yy.min()/scale, 2),
                     round((xx.max()-xx.min()+1)/scale, 2), round((yy.max()-yy.min()+1)/scale, 2)]
        first = path/(name+"-first.png")
        if first.exists():
            with Image.open(first) as image:
                assert image.convert("L").getextrema() == (0, 0)
            stale.append(name)
        enabled = {"Previous": selection not in ("Lake", "No selection") and not filtered,
                   "Next": selection != "Pine", "New Window": True}
        assert set(s["buttons"]) == set(enabled)
        centers = []
        right = 0
        for label, expected in enabled.items():
            b = s["buttons"][label]
            if linux:
                assert b["actions"] == (["click"] if expected else []), (path, name, label, b)
                if not original_run:
                    assert b["enabled"] == b["sensitive"] == expected, (path, name, label, b)
                disabled_exposed += int(not expected and b["enabled"])
            else:
                assert b["enabled"] == expected, (path, name, label)
            x, y, w, h = b["rect"]
            assert right <= x and 0 <= y and w > 0 and h > 0 and x+w <= width+1 and y+h < 80
            right = x+w
            centers.append([width-(x+w/2), y+h/2])
        toolbar[name] = centers
        focus[name] = s["focusedRole"]
    delta = abs(np.array(toolbar["wide"])-np.array(toolbar["narrow"])).max()
    assert delta <= 1 and toolbar["wide"] == toolbar["wide-again"]
    if engine == "swiftui":
        assert focus["filtered"] == "AXTextField" and focus["tab"] == "AXOutline"
    if linux:
        check_linux_focus(states, before_label=original_run)
    return dict(states=len(states), readback_lines=2*len(states) if ocr is not None else 0,
                toolbar_centers_from_right_top_pt=toolbar["wide"], resize_drift_pt=float(delta),
                focus_after_find_and_tab=[focus["filtered"], focus["tab"]], detail_ink_pt=ink,
                initially_black=stale, disabled_enabled_flags=disabled_exposed)


def compare(candidate, native):
    offsets = np.array(candidate["toolbar_centers_from_right_top_pt"])-native["toolbar_centers_from_right_top_pt"]
    assert np.abs(offsets[:, 1]).max() <= 1, ("toolbar vertical alignment", offsets)
    ink = np.array([candidate["detail_ink_pt"][s] for s in STATES])-np.array([native["detail_ink_pt"][s] for s in STATES])
    return dict(max_toolbar_center_difference_pt=np.abs(offsets).max(axis=0).tolist(),
                max_detail_ink_difference_pt=np.abs(ink).max(axis=0).tolist())


def check_pilot(root):
    centers = {}
    for engine, expected in (("swiftui", "No selection"), ("gpui", "Lagoon")):
        folder = root/"before"/engine
        states = {s["state"]: s for s in json.loads((folder/"observations.json").read_text())["states"]}
        assert any("Selected: " + expected in t["names"] for t in states["filtered"]["text"])
        _, y, _, height = states["wide"]["buttons"]["New Window"]["rect"]
        centers[engine] = y + height/2
        for name in ("wide", "filtered"):
            with Image.open(folder/(name+".png")) as image:
                assert image.size == tuple(n*states[name]["scale"] for n in states[name]["size"])
    assert centers["gpui"]-centers["swiftui"] == 32, centers


def report(root, theme=None, recorded=False):
    if theme:
        reference = json.loads((ARCHIVE/"results.json").read_text())[theme]["swiftui"]
        data = {e: grade(root/e, theme, e, require_readback=recorded) for e in LINUX}
        for run in data.values():
            run["comparison"] = compare(run, reference)
    else:
        data = {t: {e: grade(root/t/e, t, e, require_readback=recorded)
                    for e in ("swiftui", "gpui")} for t in ("light", "dark")}
        for runs in data.values():
            runs["gpui"]["comparison"] = compare(runs["gpui"], runs["swiftui"])
    output = root/"results.json"
    if recorded:
        if not theme and root.resolve() == ARCHIVE:
            check_pilot(root)
        assert json.loads(output.read_text()) == data, output
    else:
        output.write_text(json.dumps(data, indent=2)+"\n")
    print("Verified library selections, search, resizing and independent window state in", root)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=ARCHIVE)
    parser.add_argument("--linux", choices=("light", "dark"))
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    report(args.root, args.linux, args.check_recorded)
