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


def grade(folder):
    report = json.loads((folder / "observations.json").read_text())
    images = json.loads((folder / "readback.json").read_text())
    rows = report["states"]
    assert [row["state"] for row in rows] == list(STEPS) and images.keys() == STEPS.keys(), folder
    assert report["appearance"] == folder.parent.name and report["os"], folder
    handles, result = {}, {}
    for row in rows:
        state = row["state"]
        owner, count, places = STEPS[state]
        assert row["window"] == handles.setdefault(owner, row["window"]) and row["windows"] == count, state
        image = images[state]
        assert sha256((folder / (state + ".png")).read_bytes()).hexdigest() == image["sha256"], state
        for labels in (row["labels"], image["lines"]):
            if owner == "panel":
                assert "Profile" in labels and "Glass strength" in labels, (state, labels)
            else:
                expected_count = f"{len(places)} place" + ("s" if len(places) != 1 else "")
                assert expected_count in labels, (state, labels)
        assert PLACES.intersection(image["lines"]) == places, (state, image)
        if state in ("second-return", "second-typed", "first-return", "first-typed"):
            assert row["focusedRole"] == "AXWindow", (state, row["focusedRole"])
        result[state] = dict(window=owner, visible=sorted(places), focused_role=row["focusedRole"])
    assert len(set(handles.values())) == 3, folder
    return dict(os=report["os"], keyboard_ui_mode=report["keyboardUIMode"], states=result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=ARCHIVE)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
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
    print("Verified both window returns and visible results at eight checkpoints per app and appearance.")
