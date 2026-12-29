#!/usr/bin/env python3
"""Compare live Settings controls and each window's independent readback with SwiftUI."""
import argparse
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
import runpy

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/interaction/library-settings-access"
normalized = runpy.run_path(str(ROOT / "scripts/verify-library-settings.py"))["normalized"]
field_and_rows = runpy.run_path(str(ROOT / "scripts/verify-library-accessibility.py"))["field_and_rows"]

INITIAL = ("Home", True, "Medium", 50)
FINAL = ("Atlas", False, "Large", 100)
TABS = ["tab-start", *(f"tab-{i}" for i in range(1, 5))]
EXPECTED = {
    "first": INITIAL, "filtered": INITIAL, "second": INITIAL, "opened": INITIAL, "reused": INITIAL,
    "profile": ("Atlas", True, "Medium", 50), "previews": ("Atlas", False, "Medium", 50),
    "large": ("Atlas", False, "Large", 50), "picker-left": ("Atlas", False, "Large", 50),
    "medium": ("Atlas", False, "Medium", 50), "strength": ("Atlas", False, "Large", 75),
    "slider-right": ("Atlas", False, "Large", 80), "edited": FINAL,
    **dict.fromkeys(TABS, FINAL), "second-return": FINAL, "reopened": FINAL, "second-close": FINAL, "first-return": FINAL,
}
LIBRARY = {"first": 4, "filtered": 1, "second": 4, "second-return": 4, "second-close": 4, "first-return": 1}
SIZES = ("Small", "Medium", "Large")
PLACES = ("Lake", "Lagoon", "Larch", "Pine")
FIND = ("Edit", "Find places")
PROFILE = ("Edit", "Profile")
WINDOW = ("Window", "Place Library")
FOCUS = {
    **dict.fromkeys(("first", "filtered", "second"), FIND),
    **dict.fromkeys(("opened", "reused", "profile", "tab-start", "tab-4", "reopened"), PROFILE),
    **dict.fromkeys(("previews", "tab-1"), ("Button", "Show previews")),
    **dict.fromkeys(("large", "tab-2"), ("RadioButton", "Large")),
    **dict.fromkeys(("picker-left", "medium"), ("RadioButton", "Medium")),
    **dict.fromkeys(("strength", "slider-right", "edited", "tab-3"), ("Slider", "Glass strength")),
    **dict.fromkeys(("second-return", "second-close", "first-return"), WINDOW),
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def control(rows, role, name=None):
    matches = [r for r in rows if r["role"] == role and
               (name is None or name == r.get("name") or name in r.get("names", []))]
    assert len(matches) == 1, (role, name, matches)
    return matches[0]


def check_windows_focus(folder, row, target):
    """Compare UIA's focused copy with the current peer and the painted 96 DPI controls."""
    stage = row["state"]
    ui = row["automation"]
    root = ui["root"]
    title = "Place Library" if target in (WINDOW, FIND, ("Button", "New Window")) else "Library Settings"
    assert row["dpi"] == 96 and root["name"] == row["title"] == title and root["role"] == "Window", stage
    owner = root if target == WINDOW else control(ui["controls"], *target)
    assert owner["enabled"] and owner == ui["focused"], (stage, owner, ui["focused"])
    with Image.open(folder / (stage + ".png")) as image:
        assert list(image.size) == row["size"], stage
        pixels = image.convert("RGB")
    # The editor's peer is inset one pixel from the face. The slider
    # includes its ring in the hit area. Sample away from labels and thumbs.
    offsets = {"Edit": 3, "Button": 2, "RadioButton": 2, "Slider": 0}
    for peer in ui["controls"]:
        role = peer["role"]
        if role not in offsets:
            continue
        x, y, w, h = map(round, peer["rect"])
        offset = offsets[role]
        assert 0 <= x < x+w <= pixels.width and offset <= y < y+h <= pixels.height-offset, (stage, peer)
        for edge in (y-offset, y+h-1+offset):
            # The translucent blue ring is lighter than a selected segment.
            # Allow rounded ends even on the short switch.
            line = (pixels.getpixel((i, edge)) for i in range(x, x+w))
            ink = sum(80 < r < 160 and g-r > 28 and b-g > 36 and b > 240 for r, g, b in line)
            assert (ink >= w * 2/3 if peer == owner else ink <= w/10), (stage, peer["name"], edge, ink)
        if role == "Button" and peer["name"] == "Show previews":
            ends = [min(pixels.getpixel((x+i, y+h//2))) > 248 for i in (w//4, w-w//4)]
            assert ends == [peer["toggle"] == "Off", peer["toggle"] == "On"], (stage, peer)
        elif role == "RadioButton":
            # Arrow movement previews Medium while Large stays filled until Space.
            r, g, b = pixels.getpixel((x+8, y+h//2))
            assert (b-r > 120 and b-g > 60) == peer["selected"], (stage, peer)
        elif role == "Slider":
            # Locate the white 20 px thumb independently of the reported value.
            # Ignore single-pixel tick marks and the short gap after the track.
            runs = groupby(range(15, w-5), key=lambda i: min(pixels.getpixel((x+i, y+h//2))) > 248)
            thumbs = [span for white, run in runs if white and len(span := list(run)) > 10]
            assert len(thumbs) == 1 and 18 <= len(thumbs[0]) <= 21, (stage, thumbs)
            center = thumbs[0][0] + len(thumbs[0])/2
            expected = 15 + (w-30) * peer["range"]["value"]
            assert abs(center-expected) <= 1, (stage, center, expected)


def form_values(row, windows):
    nodes = row["automation"]["controls"] if windows else row["controls"]
    if windows:
        field = control(nodes, "Edit", "Profile")
        switch = control(nodes, "Button", "Show previews")
        picker = control(nodes, "Group", "Label size")
        choices = [control(nodes, "RadioButton", label) for label in SIZES]
        rail = control(nodes, "Slider", "Glass strength")
        checked = [r["name"] for r in choices if r["selected"]]
        assert picker["selection"] == checked and switch["toggle"] in ("On", "Off"), row["state"]
        on = switch["toggle"] == "On"
        r = rail["range"]
        assert r["step"] == .05 and r["page"] == .5 and not r["readOnly"], r
    else:
        field = control(nodes, "AXTextField")
        switch = control(nodes, "AXCheckBox")
        picker = control(nodes, "AXRadioGroup", "Label size")
        choices = [control(nodes, "AXRadioButton", label) for label in SIZES]
        rail = control(nodes, "AXSlider", "Glass strength")
        checked = [label for label, choice in zip(SIZES, choices) if choice["value"] == 1]
        on = bool(switch["value"])
        r = rail
    assert r["min"] == 0 and r["max"] == 1 and len(checked) == 1, row["state"]
    controls = [field, switch, picker, *choices, rail]
    assert all(c["enabled"] and min(c["rect"][2:]) > 0 for c in controls), row["state"]
    return (field["value"], on, checked[0], r["value"] * 100), [c["rect"] for c in controls]


def grade(folder, windows):
    raw = read(folder / "observations.json")
    frames = read(folder / "readback.json")
    rows = {r["state"]: r for r in raw["states"]}
    order = [n for n in EXPECTED if windows or n != "picker-left"]
    assert [r["state"] for r in raw["states"]] == order and set(frames) == set(rows), folder
    first, second, panel = [rows[n]["window"] for n in ("first", "second", "opened")]
    assert len({first, second, panel}) == 3
    focus = {}
    sizes = []
    for state, row in rows.items():
        expected = EXPECTED[state]
        name, on, label, percent = expected
        summary = f"{name} · Previews {'on' if on else 'off'} · {label} · {percent}%"
        png = folder / (state + ".png")
        assert sha256(png.read_bytes()).hexdigest() == frames[state]["sha256"], state
        with Image.open(png) as image:
            assert image.format == "PNG" and min(image.size) > 0
        lines = [normalized(s) for s in frames[state]["lines"]]
        assert summary in lines, (state, summary, lines)
        if windows:
            target = FOCUS[state]
            # The original Server capture restored focus to the New Window
            # button. Current runs and the ARM guest restore window focus.
            if state == "first-return" and folder.resolve() == (ARCHIVE / "windows/light").resolve():
                target = ("Button", "New Window")
            check_windows_focus(folder, row, target)
            f = row["automation"]["focused"]
            focus[state] = [f["role"], f["name"]]
            labels = [r["name"] for r in row["automation"]["controls"]]
        else:
            assert row["scale"] == 2, state
            focus[state] = [row["focusedRole"], *row.get("focusedNames", [])]
            labels = row["labels"]
        assert summary in labels, (state, summary, labels)
        if state in LIBRARY:
            first_window = state in ("first", "filtered", "first-return")
            assert row["window"] == (first if first_window else second)
            assert row["windows"] == (1 if first_window else 2)
            count = LIBRARY[state]
            assert f"{count} place" + ("s" if count != 1 else "") in lines, (state, lines)
            query, places, selected = ("p", ["Pine"], "No selection") if count == 1 else ("", list(PLACES), "Lake")
            for source in (labels, lines):
                assert [s for s in source if s in PLACES] == places, (state, source)
                assert "Selected: " + selected in source, (state, source)
            if windows:
                field_and_rows(row, places, selected, query)
            else:
                assert control(row["controls"], "AXTextField")["value"] == query, state
            assert ("Still water" in lines) == (state in ("first", "second")), (state, lines)
        else:
            assert row["windows"] == 3
            if state != "reopened":
                assert row["window"] == panel, state
            else:
                assert row["window"] not in (first, second)
            values, rects = form_values(row, windows)
            assert values[:3] == expected[:3] and abs(values[3] - percent) < 1e-8, (state, values, expected)
            if state == "opened":
                sizes = [rect[2:] for rect in rects]
        if not windows and raw["keyboardUIMode"] == 0:
            # SwiftUI leaves keyboard focus in Profile while AX changes the other values.
            if FOCUS[state] == WINDOW:
                assert focus[state] == ["AXWindow", "Place Library"], (state, focus[state])
            else:
                assert focus[state] == ["AXTextField", query if state in LIBRARY else name], (state, focus[state])
    return dict(states=len(rows), focus=focus, control_size=sizes)


def compare(windows, reference):
    native = grade(reference, False)
    trial = grade(windows, True)
    sizes = {}
    for name, mac, win in zip(("Profile", "Show previews", "Label size", *SIZES, "Glass strength"),
                              native["control_size"], trial["control_size"]):
        sizes[name] = dict(swiftui_pt=mac, windows_dip=win)
    return dict(shared_states=native["states"], windows_states=trial["states"],
                slider_percent=[50,75,80,100], first_window_places=1, second_window_places=4,
                control_sizes=sizes, windows_focus=trial["focus"], swiftui_focus=native["focus"],
                swiftui_keyboard_ui_mode=read(reference / "observations.json")["keyboardUIMode"])


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to verify the recordings")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("windows", type=Path, nargs="?", default=ARCHIVE / "windows/light")
    p.add_argument("--reference", type=Path, default=ARCHIVE / "light/swiftui")
    p.add_argument("--check-recorded", action="store_true")
    args = p.parse_args()
    report = compare(args.windows, args.reference)
    dest = args.windows / "results.json"
    if args.check_recorded:
        assert read(dest) == report, dest
    else:
        dest.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(f"Compared {report['shared_states']} shared Settings states and {report['windows_states']} Windows states")
