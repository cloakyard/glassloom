"""Check foreground Windows layout, input, pixel geometry and editable UI Automation ranges."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np

from fixture import read_rgb

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent / "evidence/interaction"
CHECK_WINDOW = runpy.run_path(str(SCRIPTS / "verify-windows-drawing.py"))["check_window"]
SIZES = dict(collections=[520, 352], adaptive=[584, 364], paths=[560, 360], splits=[448, 352],
             stepper=[360, 200], slider=[360, 200])
# UIA control type and orientation, hit area in device pixels, numeric range and small change.
RANGES = {
    "Column width": (50015, 1, [7, 88], [88, 287, 8]),
    "Row height": (50015, 2, [400, 7], [48, 143, 8]),
    "Quantity": (50016, 2, [20, 24], [0, 20, 2]),
    "Glass strength": (50015, 1, [280, 26], [0, 100, 5]),
}


def ranges(folder, names, states):
    data = json.loads((folder / "ranges.json").read_text())
    assert list(data) == list(states), (folder, list(data))
    for state, nodes in data.items():
        assert set(nodes) == set(names), (state, nodes)
        for name, row in nodes.items():
            actual = (row["control_type"], row["orientation"], row["size"], row["limits"])
            assert actual == RANGES[name], (state, name, actual)
            assert row["enabled"] and not row["read_only"], (state, name)
    return data


def layout(study, folder, theme, suite):
    reference = ROOT / study / theme / "swiftui"
    conditions = json.loads((reference / "conditions.json").read_text())
    assert conditions["scale"] == 2 and conditions["keyWindow"]
    assert conditions["appearance"] == ("NSAppearanceNameDarkAqua" if theme == "dark" else "NSAppearanceNameAqua")
    assert not any(conditions[k] for k in ("increaseContrast", "reduceMotion", "reduceTransparency"))
    states = suite["OFFSETS"] if study == "collections" else suite["STATES"]
    if study == "splits":
        states = (*states, *suite["EXTRA"])
    CHECK_WINDOW(study, folder, states, SIZES[study])
    inspect, compare = suite["inspect"], suite["compare"]
    if study == "collections":
        native = inspect(reference, 2, theme, native=True)
        trial = inspect(folder, 1, theme)
        result = dict(score=compare(native, trial), **trial)
    elif study == "splits":
        native = inspect(reference, 2, theme)
        trial = inspect(folder, 1, theme, windows=True)
        labels = ("Column width", "Row height")
        nodes = ranges(folder, labels, states)
        accessibility = suite["check_accessibility"](nodes, trial["leading_sizes_pt"],
                                                     role="splitter", columns=suite["UIA_COLUMNS"])
        result = dict(score=compare(native, trial, 1), accessibility=accessibility, **trial)
    else:
        native, trial = inspect(reference, 2, theme), inspect(folder, 1, theme)
        score = compare(native, trial, 1)
        result = score if study == "paths" else dict(score=score, **trial)
    return dict(swiftui_os=conditions["os"], **result)


def stepper(folder, theme, suite, *, fresh=False):
    holds = {}
    if fresh or (folder / "crossed-limit.png").exists():
        holds = {"crossed-limit": 0, "accessible": 6, "keyboard": 10, "escape": 12}
    shots = ["rest", "repeat-end", "minimum", "restored", *holds]
    CHECK_WINDOW("stepper", folder, shots, SIZES["stepper"])
    native, reference = suite["mac_run"](ROOT / "stepper" / theme / "swiftui", theme)
    states = suite["LINUX"].copy()
    for name, expected in holds.items():
        states.update({name + "-down": 12, name: expected, name + "-up": expected})
    records = ranges(folder, ("Quantity",), states)
    values = {key: rows["Quantity"]["value"] for key, rows in records.items()}
    assert values == states, values
    assert [values[k] for k in ("rest", "pressed", "down")] == native["accessibility"]["values"]
    assert all(records[k]["Quantity"]["focused"] for k in ("Up", "Down", "Home", "End", "blocked-low", "restored"))
    # Compare the arrow that dims at each limit to the direction seen in
    # SwiftUI. A valid RangeValue alone cannot establish that the face redrew.
    faces = {name: read_rgb(folder, name)[88:112, 170:190] for name in shots}
    sign = 1 if theme == "dark" else -1
    changes = {}
    for name, index in [("repeat-end", 0), ("minimum", 1)]:
        for imgs in (reference, faces):
            delta = (imgs[name] - imgs["rest"]) * sign
            halves = [round(float(a.mean()), 2) for a in np.split(delta, 2)]
            assert halves[index] < -8 and abs(halves[1-index]) < 2, (name, halves)
        changes[name] = halves
    assert np.abs(faces["restored"] - faces["rest"]).mean() < 2, folder
    for name, expected in holds.items():
        baseline = "minimum" if expected == 0 else "restored"
        # The value alone misses a lower arrow left visibly pressed.
        error = np.abs(faces[name][12:] - faces[baseline][12:]).mean()
        assert error < 2, (folder, name, "held arrow", error)
    return dict(swiftui_os=native["os"], states=values, limits=RANGES["Quantity"][3], half_changes=changes)


def slider(folder, theme):
    states = {"rest": 50, "snap": 70, "left": 65, "restored": 50}
    CHECK_WINDOW("slider", folder, states, SIZES["slider"])
    records = ranges(folder, ("Glass strength",), states)
    ends = {}
    for state, expected in states.items():
        row = records[state]["Glass strength"]
        assert row["value"] == expected and row["focused"] == (state != "rest"), (state, row)
        image = read_rgb(folder, state)
        # Measure solid accent pixels along the track, clear of the focus ring.
        accent = (10, 132, 255) if theme == "dark" else (0, 122, 255)
        mask = (np.abs(image - accent).max(axis=2) <= 2)
        track = mask[mask.sum(axis=1) > 80]
        assert len(track) >= 4, state
        ends[state] = int(np.nonzero(track)[1].max())
    assert ends["restored"] == ends["rest"]
    for state in ("snap", "left"):
        error = ends[state] - ends["rest"] - (states[state]-50)*2.5
        assert abs(error) <= 2, (state, ends)
    return dict(states=states, limits=RANGES["Glass strength"][3], track_ends_px=ends)


def verify(study, folder, theme, *, fresh=False):
    if study == "slider":
        report = slider(folder, theme)
    else:
        suite = runpy.run_path(str(SCRIPTS / f"verify-{study}.py"))
        if study == "stepper":
            report = stepper(folder, theme, suite, fresh=fresh)
        else:
            report = layout(study, folder, theme, suite)
    return dict(windows_dpi=96, appearance=theme, **report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--study", choices=SIZES)
    args = parser.parse_args()
    for study in ([args.study] if args.study else SIZES):
        for theme in ("light", "dark"):
            folder = args.capture / study / theme if args.capture else ROOT / study / "windows" / theme
            report = verify(study, folder, theme, fresh=bool(args.capture) and not args.check_recorded)
            path = folder / "results.json"
            if args.check_recorded:
                assert json.loads(path.read_text()) == report, path
            else:
                path.write_text(json.dumps(report, indent=2) + "\n")
            print(study, theme, report.get("score", report.get("states")))
