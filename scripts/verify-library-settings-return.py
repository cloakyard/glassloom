#!/usr/bin/env python3
"""Grade the receiving window and the visible filter results across two dismissals."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

ARCHIVE = Path(__file__).resolve().parents[1] / "evidence/interaction/library-settings-return"
PLACES = {"Pine", "Lake", "Lagoon", "Larch"}
PINE, LA, LAKE = {"Pine"}, {"Lake", "Lagoon", "Larch"}, {"Lake"}
STEPS = {
    "first-filtered": ("first", 1, PINE), "second-filtered": ("second", 2, LA),
    "settings": ("panel", 3, set()), "second-return": ("second", 2, LA),
    "second-typed": ("second", 2, LA), "second-refocused": ("second", 2, LAKE),
    "first-return": ("first", 1, PINE), "first-typed": ("first", 1, PINE),
}


def grade(folder, platform="macos", require_images=True):
    report = json.loads((folder / "observations.json").read_text())
    readback = folder / "readback.json"
    images = json.loads(readback.read_text()) if require_images or readback.exists() else {}
    rows = report["states"]
    if images:
        assert set(images) == {row["state"] for row in rows}, folder
    if platform == "windows":
        assert [row["state"] for row in rows[:3]] == ["first", "first-filtered", "second"], folder
        assert rows[0]["window"] == rows[1]["window"] and rows[2]["window"] == rows[3]["window"], folder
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
            focus = (ui["focused"] or {}).get("role", "")
            assert row["dpi"] == 96, (state, row["dpi"])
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
                assert expected_count in labels, (state, labels)
        if state in ("second-return", "second-typed", "first-return", "first-typed"):
            if platform == "windows":
                assert focus and focus != "Edit", (state, focus)
            else:
                assert focus == ("frame" if platform == "linux" else "AXWindow"), (state, focus)
        result[state] = dict(window=owner, visible=visible, focused_role=focus)
    assert len(set(handles.values())) == 3, folder
    if platform == "macos":
        return dict(os=report["os"], keyboard_ui_mode=report["keyboardUIMode"], states=result)
    return dict(states=result)


if __name__ == "__main__":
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
