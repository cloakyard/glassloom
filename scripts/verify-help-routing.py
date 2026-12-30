"""Check local HelpLink routing, focus and hit observations without initiating external help."""

import argparse
import json
from pathlib import Path

ARCHIVE = Path(__file__).resolve().parents[1] / "evidence/verification/help-routing"
LABEL = "Calendar help"


def grade_mac(host, width, rows):
    # AXPress again while open calls the same action. A mouse click in the
    # same location instead dismisses the panel without reopening it.
    steps = [
        ("start", False, 0),
        ("press", True, 1),
        ("press", True, 2),
        ("press-done", False, 2),
        ("click", True, 3),
        ("escape", False, 3),
        ("click", True, 4),
        ("click-done", False, 4),
        ("click", True, 5),
        ("click", False, 5),
    ]
    assert len(rows) == len(steps)
    for row, (step, opened, activations) in zip(rows, steps):
        assert row["step"] == step and row["activations"] == activations, row
        assert ("Done" in row) == opened, row
        assert row[LABEL] == rows[0][LABEL] and row[LABEL][2:] == [width, width]
        if opened:
            assert row["Done"] == rows[1]["Done"]
            assert row["doneCenterInApp"] == ["AXButton", "Done"], row
        if host == "swiftui":
            assert row["focus"] == ["AXWindow", "Almanac"]
        else:
            if step != "start":
                assert row["focus"] == ["AXButton", "Done" if opened else LABEL], row
            sibling = ["AXWindow", "Almanac"] if opened else ["AXCheckBox", "Desktop"]
            assert row["siblingHit"] == sibling, row
        if step == "click":
            assert row["hit"] == ["AXButton", LABEL], row
            assert row["hitX"] == (3 if activations == 4 else width / 2), row
        if step == "click-done":
            assert row["hit"] == ["AXButton", "Done"], row
        assert row["outside"] == [False] * 4, row
        assert row["inside"] == [True] * 4, row
        assert row["helpCenter"] == ["AXButton", LABEL], row


def grade_covered(rows):
    assert [row["step"] for row in rows] == ["start", "press", "press-done"]
    assert [row["activations"] for row in rows] == [0, 1, 1]
    for i, row in enumerate(rows):
        assert row[LABEL] == rows[0][LABEL] and row[LABEL][2:] == [24, 24]
        assert ("Done" in row) == (i == 1), row
        assert row["leading"] == ["AXWindow", "Almanac"], row
        assert row["trailing"] == ["AXButton", LABEL], row
        if i:
            assert row["focus"] == ["AXButton", "Done" if i == 1 else LABEL], row


def grade(folder, web):
    for host, width in (("swiftui", 24), ("glassloom", 24), ("glassloom-touch", 44)):
        assert (folder / f"{host}.log").read_text().splitlines() == [LABEL] * 5
        grade_mac(host, width, json.loads((folder / f"{host}.json").read_text()))

    grade_covered(json.loads((folder / "glassloom-covered.json").read_text()))
    runs = json.loads(web.read_text())["runs"]
    assert [(r["engine"], r["touch"]) for r in runs] == [
        (engine, touch)
        for engine in ("chromium", "webkit", "firefox")
        for touch in (False, True)
    ]
    for run in runs:
        size = 44 if run["touch"] else 24
        assert run["width"] == run["height"] == size
        assert run["steps"] == [
            ["Enter", "Space"],
            ["pointer", "Escape"],
            ["Space", "pointer"],
        ]
        assert run["calls"] == ["open", "done", "open", "escape", "open", "done"]
    print("Verified 12 local help cycles, a half-covered Mac opener and 18 Web cycles.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mac", type=Path, default=ARCHIVE)
    parser.add_argument("--web", type=Path, default=ARCHIVE / "web.json")
    args = parser.parse_args()
    grade(args.mac, args.web)
