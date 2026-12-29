#!/usr/bin/env python3
"""Grade the receiving window and the visible filter results across two dismissals."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import runpy

ARCHIVE = Path(__file__).resolve().parents[1] / "evidence/interaction/library-settings-return"
PLACES = {"Pine", "Lake", "Lagoon", "Larch"}
PINE, LA, LAKE = {"Pine"}, {"Lake", "Lagoon", "Larch"}, {"Lake"}
STEPS = {
    "first-filtered": ("first", 1, PINE), "second-filtered": ("second", 2, LA),
    "settings": ("panel", 3, set()), "second-return": ("second", 2, LA),
    "second-typed": ("second", 2, LA), "second-refocused": ("second", 2, LAKE),
    "first-return": ("first", 1, PINE), "first-typed": ("first", 1, PINE),
}
RETURNED = ("second-return", "second-typed", "first-return", "first-typed")


def check_windows(folder, rows, images):
    access = runpy.run_path(str(Path(__file__).with_name("verify-library-settings-access.py")))
    assert [row["state"] for row in rows] == ["first", "first-filtered", "second", *list(STEPS)[1:]], folder
    for i, count in ((0, 1), (2, 2)):
        row = rows[i]
        assert row["window"] == rows[i+1]["window"] and row["windows"] == count, folder
        if images:
            state = row["state"]
            assert sha256((folder / (state+".png")).read_bytes()).hexdigest() == images[state]["sha256"], state
    for row in rows:
        state = row["state"]
        if state == "settings":
            access["check_windows_focus"](folder, row, access["PROFILE"])
            continue
        target = access["WINDOW"] if state in RETURNED else access["FIND"]
        access["check_windows_focus"](folder, row, target)
        # Ctrl+A replaces the second window's query with k. Bare Z after
        # dismissal must not change either window's stored field value.
        if state in ("first", "second"):
            places, query = PLACES, ""
        else:
            places = STEPS[state][2]
            query = "p" if places == PINE else "k" if places == LAKE else "la"
        names = [name for name in access["PLACES"] if name in places]
        access["field_and_rows"](row, names, "No selection" if places == PINE else "Lake", query)


def grade(folder, platform="macos", require_images=True):
    report = json.loads((folder / "observations.json").read_text())
    readback = folder / "readback.json"
    images = json.loads(readback.read_text()) if require_images or readback.exists() else {}
    rows = report["states"]
    if images:
        assert set(images) == {row["state"] for row in rows}, folder
    if platform == "windows":
        check_windows(folder, rows, images)
        rows = [row for row in rows if row["state"] not in ("first", "second")]
    assert [row["state"] for row in rows] == list(STEPS), folder
    if platform == "macos":
        assert report["appearance"] == folder.parent.name and report["os"], folder
    handles, result = {}, {}
    for row in rows:
        state = row["state"]
        owner, count, places = STEPS[state]
        assert row["window"] == handles.setdefault(owner, row["window"]) and row["windows"] == count, state
        if platform == "windows":
            ui = row["automation"]
            semantic = [control["name"] for control in ui["controls"]]
            focus = ui["focused"]["role"]
        else:
            semantic, focus = row["labels"], row["focusedRole"]
        if platform == "linux":
            # A stale result from the other library can have the right count.
            assert PLACES.intersection(semantic) == places, (state, semantic)
            if state in ("first-filtered", "second-filtered", "settings", "second-refocused"):
                assert focus == "entry", (state, focus)
        labels_to_check = [semantic]
        visible = None
        if images:
            image = images[state]
            assert sha256((folder / (state + ".png")).read_bytes()).hexdigest() == image["sha256"], state
            visible = sorted(PLACES.intersection(image["lines"]))
            assert visible == sorted(places), (state, image)
            labels_to_check.append(image["lines"])
        for labels in labels_to_check:
            if owner == "panel":
                assert "Profile" in labels and "Glass strength" in labels, (state, labels)
            else:
                expected_count = f"{len(places)} place" + ("s" if len(places) != 1 else "")
                selection = "Selected: No selection" if owner == "first" else "Selected: Lake"
                assert expected_count in labels and selection in labels, (state, labels)
        if state in RETURNED and platform != "windows":
            assert focus == ("frame" if platform == "linux" else "AXWindow"), (state, focus)
        result[state] = dict(window=owner, visible=visible, focused_role=focus)
    assert len(set(handles.values())) == 3, folder
    if platform == "macos":
        return dict(os=report["os"], keyboard_ui_mode=report["keyboardUIMode"], states=result)
    return dict(states=result)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to verify the recordings")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=ARCHIVE)
    parser.add_argument("--check-recorded", action="store_true")
    platform = parser.add_mutually_exclusive_group()
    platform.add_argument("--linux", choices=("light", "dark"))
    platform.add_argument("--windows", action="store_true")
    args = parser.parse_args()
    if args.windows:
        results = grade(args.root, "windows")
    elif args.linux:
        results = {}
        for backend in ("x11", "wayland"):
            for scale in (1, 2):
                name = f"{backend}-{scale}"
                folder = args.root / name
                data = json.loads((folder / "observations.json").read_text())
                assert data["appearance"] == args.linux and data["backend"] == backend, folder
                assert all(row["scale"] == scale for row in data["states"]), folder
                results[name] = grade(folder, "linux", require_images=args.check_recorded)
    else:
        results = {theme: {app: grade(args.root / theme / app) for app in ("swiftui", "gpui")}
                   for theme in ("light", "dark")}
        for theme, apps in results.items():
            for field in ("os", "keyboard_ui_mode"):
                assert apps["swiftui"][field] == apps["gpui"][field], (theme, field)
    dest = args.root / "results.json"
    if args.check_recorded:
        assert json.loads(dest.read_text()) == results, dest
    else:
        dest.write_text(json.dumps(results, indent=2) + "\n")
    print("Verified eight keyboard checkpoints and both window returns in", args.root)
