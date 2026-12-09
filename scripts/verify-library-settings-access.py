#!/usr/bin/env python3
"""Compare live Settings controls and each window's independent readback with SwiftUI."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import runpy

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/interaction/library-settings-access"
normalized = runpy.run_path(str(ROOT / "scripts/verify-library-settings.py"))["normalized"]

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


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def control(rows, role, name=None):
    matches = [r for r in rows if r["role"] == role and
               (name is None or name == r.get("name") or name in r.get("names", []))]
    assert len(matches) == 1, (role, name, matches)
    return matches[0]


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
            assert row["dpi"] == 96, state
            f = row["automation"]["focused"]
            focus[state] = [f["role"], f["name"]] if f else []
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
            field = control(row["automation"]["controls"], "Edit", "Find places") if windows else control(row["controls"], "AXTextField")
            assert field["value"] == ("p" if count == 1 else ""), (state, field)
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
    if windows:
        assert focus["picker-left"] == ["RadioButton", "Medium"], focus["picker-left"]
        assert focus["slider-right"] == ["Slider", "Glass strength"], focus["slider-right"]
        traversal = [focus[s] for s in TABS]
        assert traversal == [["Edit", "Profile"], ["Button", "Show previews"], ["RadioButton", "Large"],
                             ["Slider", "Glass strength"], ["Edit", "Profile"]], traversal
    elif raw["keyboardUIMode"] == 0:
        assert all(focus[s][0] == "AXTextField" and "Atlas" in focus[s] for s in TABS), focus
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
