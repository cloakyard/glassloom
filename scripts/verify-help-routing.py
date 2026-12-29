"""Check local HelpLink routing, focus and hit observations without initiating external help."""

import argparse
import json
from pathlib import Path

ARCHIVE = Path(__file__).resolve().parents[1] / "evidence/verification/help-routing"
LABEL = "Calendar help"


def grade(folder, web):
    assert (folder / "swiftui.log").read_text().splitlines() == [LABEL] * 3
    for host, width in (("swiftui", 24), ("glassloom", 24), ("glassloom-touch", 44)):
        rows = json.loads((folder / f"{host}.json").read_text())
        steps = [
            "start",
            "press",
            "press-done",
            "click",
            "escape",
            "click",
            "click-done",
        ]
        assert [r["step"] for r in rows] == steps
        for i, row in enumerate(rows):
            opened = i in (1, 3, 5)
            assert ("Done" in row) == opened, row
            assert row[LABEL] == rows[0][LABEL] and row[LABEL][2:] == [width, width]
            if opened:
                assert row["Done"] == rows[1]["Done"]
                assert row["doneCenterInApp"] == ["AXButton", "Done"], row
            if host == "swiftui":
                assert row["focus"] == ["AXWindow", "Almanac"]
            elif i:
                assert row["focus"] == ["AXButton", "Done" if opened else LABEL], row
            if row["step"] == "click":
                assert row["hit"] == ["AXButton", LABEL], row
                assert row["hitX"] == (width / 2 if i == 3 else 3), row
            if row["step"] == "click-done":
                assert row["hit"] == ["AXButton", "Done"], row
            assert row["outside"] == [False] * 4, row
            # The native popover leaves its opener visible to accessibility.
            # The Glassloom overlay currently covers the entire parent.
            covered = opened and host != "swiftui"
            assert row["inside"] == [not covered] * 4, row
            expected = ["AXWindow", "Almanac"] if covered else ["AXButton", LABEL]
            assert row["helpCenter"] == expected, row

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
    print("Verified nine local help cycles across three Mac layouts and 18 on Web.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mac", type=Path, default=ARCHIVE)
    parser.add_argument("--web", type=Path, default=ARCHIVE / "web.json")
    args = parser.parse_args()
    grade(args.mac, args.web)
