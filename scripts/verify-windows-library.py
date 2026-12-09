#!/usr/bin/env python3
"""Compare Windows desktop screenshots and window identity with the recorded SwiftUI library."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
NAV = runpy.run_path(str(ROOT / "scripts/verify-library.py"))
ACTIONS = runpy.run_path(str(ROOT / "scripts/verify-library-actions.py"))


missing_client_band = runpy.run_path(str(ROOT / "ports/windows/window_pixels.py"))["missing_client_band"]


def read_lines(folder, record, state):
    png = folder / (state + ".png")
    entry = record[state]
    assert sha256(png.read_bytes()).hexdigest() == entry["sha256"], (png, "stale text readback")
    return [ACTIONS["normalized"](line) for line in entry["lines"]]


def observations(folder, states):
    rows = json.loads((folder / "observations.json").read_text())["states"]
    assert [r["state"] for r in rows] == list(states), (folder, "incomplete replay")
    for row in rows:
        assert row["title"] == "Place Library" and row["dpi"] == 96, row
        with Image.open(folder / (row["state"] + ".png")) as im:
            assert list(im.size) == row["size"], row
            assert not missing_client_band(im), (folder, row["state"], "incomplete client pixels")
    return rows


def focus_report(rows):
    focus = {}
    roles = set()
    names = set()
    for row in rows:
        automation = row["automation"]
        assert automation["root"]["name"] == "Place Library", row["state"]
        node = automation["focused"]
        focus[row["state"]] = [node["role"], node["name"]] if node else None
        for node in automation["controls"]:
            roles.add(node["role"])
            if node["name"]:
                names.add(node["name"])
    return dict(focus_by_state=focus, descendant_roles=sorted(roles), named_descendants=sorted(names))


def detail_ink(image, scale):
    # Same 245 × 28 pt region as the native selection readback.
    lum = np.asarray(image.convert("L"), dtype=int)
    cut = lum[72*scale:100*scale, 205*scale:450*scale]
    y, x = np.where(abs(cut - lum[-40*scale, -40*scale]) > 55)
    assert len(x) > 80 * scale**2
    return np.array([205+x.min()/scale, 72+y.min()/scale,
                     (x.max()-x.min()+1)/scale, (y.max()-y.min()+1)/scale])


def navigation(folder, source, readback, reference):
    rows = observations(folder, NAV["STATES"])
    assert set(readback) == set(reference) == set(NAV["STATES"])
    original = rows[0]["window"]
    second = next(r["window"] for r in rows if r["state"] == "second")
    assert original != second
    outcomes, ink_errors = {}, []
    for row in rows:
        name = row["state"]
        other = name.startswith("second")
        assert row["window"] == (second if other else original) and row["windows"] == (2 if other else 1)
        narrowed = name in ("narrow", "filtered", "tab", "pine", "restored")
        assert row["size"] == [500 if narrowed else 680, 400]
        with Image.open(folder / (name + ".png")) as win, Image.open(source / (name + ".png")) as mac:
            ink_errors.append(abs(detail_ink(win, 1) - detail_ink(mac, 2)))
        actual = read_lines(folder, readback, name)
        expected = read_lines(source, reference, name)
        assert expected[0] == "Selected: " + NAV["STATES"][name] and len(expected) == 2
        assert all(label in actual for label in expected), (folder, name, expected, actual)
        outcomes[name] = expected
    return dict(states=len(rows), selection_and_count=outcomes,
                max_detail_ink_difference_pt=np.max(ink_errors, axis=0).tolist(), automation=focus_report(rows))


def action_outcome(lines):
    # OCR occasionally puts a sidebar label and a menu item on the same line.
    text = " ".join(lines)
    selected = re.search(r"Selected: (No selection|Lake|Lagoon|Larch|Pine)\b", text)
    count = re.search(r"\b([1-4]) places?\b", text)
    assert selected, lines
    receipt = re.search(r"Reviews: (\d+)\s*[·•-]?\s*Removed: (\d+)\b", text)
    question = re.search(r"\b(Review|Remove) (Lake|Lagoon|Larch|Pine)\?", text)
    menu = [c for c in ACTIONS["COMMANDS"] if c in text]
    if question:
        panel = "alert" if question[1] == "Review" else "confirmation"
        assert not menu and "Cancel" in text
        if panel == "alert":
            assert "Mark reviewed" in text, lines
        else:
            assert any(re.search(r"\bRemove$", line) for line in lines), lines
    else:
        panel = "menu" if menu else "list"
        assert "Cancel" not in text and "Mark reviewed" not in text, lines
        assert not menu or tuple(menu) == ACTIONS["COMMANDS"], lines
    if count:
        places = int(count[1])
    else:
        # The review alert covers part of the count. Its four sidebar rows
        # remain legible, including when Vision attaches a panel edge to Lake.
        assert panel == "alert", lines
        sidebar = {m[1] for line in lines if (m := re.fullmatch(r"(Lake|Lagoon|Larch|Pine)[ |l]*", line))}
        assert sidebar == {"Lake", "Lagoon", "Larch", "Pine"}, lines
        places = len(sidebar)
    return dict(selection=selected[1], places=places, panel=panel,
                command_target=question[2] if question else None,
                receipts=list(map(int, receipt.groups())) if receipt else None)


def actions(folder, source, readback, reference):
    states = ACTIONS["STATES"]
    rows = observations(folder, ("initial", *states))
    assert set(readback) == {"initial", *states} and set(reference) == set(states)
    assert len({r["window"] for r in rows}) == 1
    assert all(r["windows"] == 1 and r["size"] == [680, 400] for r in rows)
    assert action_outcome(read_lines(folder, readback, "initial"))["selection"] == "Lake"
    outcomes = {}
    for state in states:
        native = action_outcome(read_lines(source, reference, state))
        # SwiftUI did not handle Shift-F10 on the reference Mac. Windows uses
        # the same commands as a secondary click, followed by Down and Return.
        equivalent = {"keyboard-menu": "menu", "keyboard-result": "alert"}.get(state, state)
        expected = action_outcome(read_lines(source, reference, equivalent))
        actual = action_outcome(read_lines(folder, readback, state))
        if state != equivalent:
            assert native["panel"] == "list"
        if expected["panel"] in ("alert", "confirmation") and actual["receipts"] is None:
            expected["receipts"] = None  # the overlay can cover the receipt
        if expected["receipts"] is None and actual["receipts"] is not None:
            assert expected["panel"] in ("alert", "confirmation")
            expected["receipts"] = [int(states.index(state) >= states.index("reviewed")), 0]
        assert actual == expected, (state, actual, expected)
        if actual["panel"] in ("list", "menu"):
            assert actual["receipts"] is not None, (state, "unreadable action counts")
        outcomes[state] = actual
    def shadow(path, scale):
        with Image.open(path / "confirmation.png") as im:
            return ACTIONS["shadow_profile"](np.asarray(im.convert("L")), scale)
    ours, native = shadow(folder, 1), shadow(source, 2)
    return dict(states=len(states), outcomes=outcomes, windows_shadow=ours, swiftui_shadow=native,
                shadow_mae=round(float(np.mean(np.abs(np.array(ours)-native))), 2), automation=focus_report(rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=("navigation", "actions"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    folder = args.directory
    script, grade = (NAV, navigation) if args.study == "navigation" else (ACTIONS, actions)
    source = script["ARCHIVE"] / "light/swiftui"
    report = grade(folder, source, json.loads((folder / "readback.json").read_text()),
                   json.loads((source / "readback.json").read_text()))
    output = folder / "results.json"
    if args.check_recorded:
        assert report == json.loads(output.read_text()), output
    else:
        output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(f"Graded {report['states']} Windows {args.study} states against SwiftUI")


if __name__ == "__main__":
    main()
