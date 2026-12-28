#!/usr/bin/env python3
"""Compare external macOS tab accessibility observations from scripts/check-tab-access."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "evidence/verification/tabs/mac"
LABELS = ["Library", "Folders"]
STEPS = {"root": 0, "folders": 1, "reselect": 1, "library": 0, "retained": 1}
BUTTONS = ({"Open album", "Back", "Home", "Restore"}, {"Landscapes", "Favorites", "Hide sidebar"})


def read(folder, name):
    return json.loads((folder / f"{name}.json").read_bytes())


def status(tab):
    return f"tab={tab} path= folder=0 split=all"


def log(folder):
    return [s for s in (folder / "events.txt").read_text().splitlines() if s.startswith("navigation ")]


def baseline(folder, os):
    row = read(folder, "root")
    assert row["os"] == os and row["windowSizePt"] == [620, 433]
    assert set(row["buttons"]) == BUTTONS[0], "Incomplete baseline tree"
    assert row["items"] == row["groups"] == []
    assert log(folder) == ["navigation initial " + status(0)]
    print("Before: Library content present, no AXTabGroup or AXRadioButton")


def check(folder, os, native):
    # The reference window is borderless. The public GPUI example uses a title bar.
    title = 0 if native else 33
    frames = []
    for step, selected in STEPS.items():
        row = read(folder, step)
        assert row["os"] == os and row["windowSizePt"] == [620, 400+title]
        assert row["focusRole"] == "AXWindow", (step, row["focusRole"])
        assert sorted(row["buttons"]) == sorted(BUTTONS[selected]), (step, row["buttons"])
        assert len(row["groups"]) == 1, (step, "expected one tab group", row["groups"])
        group = row["groups"][0]
        assert group["role"] == "AXTabGroup" and group["tabs"] == LABELS, (step, group)
        assert len(group["windowPt"]) == 4
        assert max(abs(a-b) for a, b in zip(group["windowPt"], (0, title, 620, 400))) <= 1, (step, group)
        assert [item["name"] for item in row["items"]] == LABELS, step
        for index, item in enumerate(row["items"]):
            assert item["role"] == "AXRadioButton" and item["group"] == 0, (step, item)
            assert item["enabled"] is True and "AXPress" in item["actions"], (step, item)
            assert item["selected"] is (selected == index) and item["focused"] is False, (step, item)
            x, y, w, h = item["windowPt"]
            frames.append((x+w/2, y-title+h/2, w, h))
        assert frames[-2][0] < 310 < frames[-1][0], (step, frames[-2:])
        assert frames[-2:] == frames[:2], (step, "item bounds changed")
    changes = [status(tab) for tab in (1, 0, 1)]
    if native:
        assert (folder / "states.txt").read_text().splitlines() == [
            f"{step} {status(tab)}" for step, tab in STEPS.items()
        ]
        assert (folder / "events.txt").read_text().splitlines() == changes
    else:
        expected = ["navigation initial " + status(0)] + ["navigation event " + s for s in changes]
        assert log(folder) == expected, (folder, log(folder))
    return frames


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--swiftui", type=Path, default=ROOT / "swiftui")
    parser.add_argument("--before", type=Path, default=ROOT / "before")
    parser.add_argument("--gpui", type=Path, default=ROOT / "gpui")
    parser.add_argument("--baseline-only", action="store_true", help="Check the reference and missing tabs only")
    args = parser.parse_args()
    conditions = read(args.swiftui, "conditions")
    os = conditions["os"]
    assert os.startswith("Version 27.") and conditions["keyWindow"] and conditions["scale"] == 2
    assert conditions["appearance"] == "NSAppearanceNameAqua"
    assert not any(conditions[key] for key in ("increaseContrast", "reduceMotion", "reduceTransparency"))
    native = check(args.swiftui, os, True)
    print("SwiftUI: 5 states, 4 AXPress actions and 3 changes")
    baseline(args.before, os)
    if args.baseline_only:
        return
    if not (args.gpui / "root.json").exists():
        parser.error(f"Missing GPUI replay at {args.gpui}. Run scripts/check-tab-access with a navigation binary.")
    if not read(args.gpui, "root")["items"]:
        parser.error(f"No AXRadioButton tabs appeared in {args.gpui / 'root.json'}.")
    current = check(args.gpui, os, False)
    errors = [[abs(a-b) for a, b in zip(source, result)] for source, result in zip(native, current)]
    dx, dy, dw, dh = [max(axis) for axis in zip(*errors)]
    # GPUI reserves at least 71 pt per item. SwiftUI fits these labels into 65 and 67 pt.
    assert all(abs(w-71) <= 1 for _, _, w, _ in current), current
    assert dx <= 3 and dy <= 2 and dw <= 7 and dh <= 4, (dx, dy, dw, dh)
    print("GPUI: 5 states, 4 AXPress actions and 3 changes")
    print(f"Maximum item differences in pt: center ({dx:g}, {dy:g}), size ({dw:g}, {dh:g})")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with Python assertions enabled")
    main()
