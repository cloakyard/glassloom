#!/usr/bin/env python3
"""Compare the visible result of clicking across the join between navigation buttons."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

ARCHIVE = Path(__file__).resolve().parents[1] / "evidence/interaction/library-toolbar-capsule/hit"
BASELINE_OFFSETS = [-8, -5, -3, -1, 0, 1, 3, 5, 8]


def selected(folder, name, readback):
    record = readback[name]
    image = folder / (name + ".png")
    assert sha256(image.read_bytes()).hexdigest() == record["sha256"], image
    assert "4 places" in record["lines"], image
    selection, = [text.removeprefix("Selected: ") for text in record["lines"] if text.startswith("Selected: ")]
    return selection


def grade(folder, theme, offsets):
    meta = json.loads((folder / "observations.json").read_text())
    rows = meta["states"]
    assert meta["appearance"] == theme and meta["offsets_pt"] == offsets
    assert [row["state"] for row in rows] == [f"{phase}-{offset}" for offset in offsets for phase in ("start", "click")]
    assert len({row["window"] for row in rows}) == 1 and all(row["scale"] == 2 and row["translation_pt"] == [0, 0] for row in rows)
    readback = json.loads((folder / "readback.json").read_text())
    actions = []
    for offset in offsets:
        assert selected(folder, f"start-{offset}", readback) == "Lagoon", (folder, offset)
        result = selected(folder, f"click-{offset}", readback)
        actions.append({"Lake": "Previous", "Lagoon": "No action", "Larch": "Next"}[result])
    assert actions[0] == "Previous" and actions[-1] == "Next", (folder, actions)
    return actions


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?", default=ARCHIVE)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    offsets = json.loads((args.directory / "light/swiftui/observations.json").read_text())["offsets_pt"]
    assert offsets in (BASELINE_OFFSETS, list(range(-8, 9)))
    report = {"offsets_from_midpoint_pt": offsets, "themes": {}}
    for theme in ("light", "dark"):
        results = {app: grade(args.directory / theme / app, theme, offsets) for app in ("swiftui", "gpui")}
        results["different_offsets_pt"] = [x for x, native, rust in zip(offsets, results["swiftui"], results["gpui"]) if native != rust]
        report["themes"][theme] = results
        if len(offsets) == 17:
            assert not results["different_offsets_pt"], (theme, results)
    path = args.directory / "results.json"
    if args.check_recorded:
        assert json.loads(path.read_text()) == report, path
    else:
        path.write_text(json.dumps(report, indent=2) + "\n")
    print("Verified", len(offsets), "click positions per appearance. Differing offsets:",
          {theme: row["different_offsets_pt"] for theme, row in report["themes"].items()})
