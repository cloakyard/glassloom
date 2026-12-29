"""Regrade the Mac system status item against a live SwiftUI menu and window."""

import argparse
import json
from pathlib import Path

ARCHIVE = Path(__file__).resolve().parents[1] / "evidence/verification/status-mac"
MENU = ("menu", "skip", "again", "scan", "toggle")
PANEL = ("panel", "advance", "reopen", "toggle-panel", "outside")
INITIAL = [("initial", "peer")]
COMMANDS = [
    ("menu", "click"),
    ("skip", "down"),
    ("cancel", "escape"),
    ("again", "click"),
    ("scan", "down"),
    ("import", "enter"),
    ("toggle", "click"),
    ("close", "click"),
]
SWITCH = [
    ("right-menu", "right"),
    ("deactivate-menu", "peer"),
    ("return-menu", "click"),
    ("leave-menu", "escape"),
    ("panel-mode", "v"),
    ("switch", "peer"),
]
DETAILS = [
    ("panel", "click"),
    ("advance", "tab"),
    ("cancel-panel", "escape"),
    ("reopen", "click"),
    ("done", "done"),
    ("toggle-panel", "click"),
    ("close-panel", "click"),
    ("outside", "click"),
    ("deactivate-panel", "peer"),
]


def rows(path, plan):
    data = json.loads(path.read_text())
    assert [(row["step"], row["input"]) for row in data] == plan, path
    return {row["step"]: row for row in data}


def below(anchor, popup):
    x, y, width, height = anchor
    px, py, pw, ph = popup
    assert min(width, height, pw, ph) > 0 and x < px + pw and px < x + width
    gap = py - y - height
    assert 0 <= gap <= 10, (popup, anchor)
    return gap


def verify(folder):
    menu = rows(folder / "menu.json", INITIAL + COMMANDS)
    panel = rows(folder / "panel.json", INITIAL + DETAILS)
    plan = INITIAL + COMMANDS + SWITCH + DETAILS[:2] + [("wrap", "tab")] + DETAILS[2:]
    glass = rows(folder / "glassloom.json", plan)
    status, trigger = glass["initial"]["status"], glass["initial"]["Capture"]
    assert status[2] > 0 and status[3] > 0
    assert all(
        row["status"] == status
        for group in (menu, panel, glass)
        for row in group.values()
    )
    for group in (menu, panel):
        assert all(row["front"] == "peer" for row in group.values())
    for name, row in glass.items():
        assert row["front"] == ("peer" if row["input"] == "peer" else "owner"), name
        assert row["Capture"] == trigger and row["window"] == glass["initial"]["window"]
        focus = ["AXButton", "Capture"]
        if name in MENU + ("right-menu", "return-menu"):
            focus = (
                ["AXMenuItem", "Scan Document"]
                if name in ("skip", "scan")
                else ["AXMenu", "Capture"]
            )
        if name in PANEL + ("wrap",):
            focus = ["AXButton", "Done" if name == "advance" else "Next device"]
        assert row["focus"] == focus, (name, row)
    for group, wanted in ((menu, MENU), (glass, MENU + ("right-menu", "return-menu"))):
        for name, row in group.items():
            assert ("menu" in row) == (name in wanted), name
            if name not in wanted:
                continue
            assert row["commands"] == ["Take Photo", "Scan Document", "Add Sketch"]
            assert row["enabled"] == [False, True, False]
            assert row["selected"] == (
                ["Scan Document"] if name in ("skip", "scan") else []
            )
            assert row["menu"][2:] == menu["menu"]["menu"][2:]
            assert row["menu"] == group["menu"]["menu"]
    for group, wanted in ((panel, PANEL), (glass, PANEL + ("wrap",))):
        for name, row in group.items():
            assert ("Done" in row) == ("Next device" in row) == (name in wanted), name
            if name not in wanted:
                continue
            if group is panel:
                assert row["window"][2:] == [288, 162]
                assert row["focus"] == ["AXWindow", ""]
                below(status, row["window"])
            for label in ("Done", "Next device"):
                assert row[label] == group["panel"][label]
                x, y, w, h = row["window"]
                bx, by, bw, bh = row[label]
                assert (
                    min(bw, bh) > 0 and x <= bx <= x + w - bw and y <= by <= y + h - bh
                )
    assert (folder / "menu.log").read_text().splitlines() == ["Scan Document"]
    assert (folder / "actions.tsv").read_text().splitlines() == [
        "registered\tScanner\tStandard\t0",
        "Field record\tScanner\tStandard\t1",
        "style\tScanner\tStandard\t1",
    ]
    native = below(status, menu["menu"]["menu"])
    owned = below(trigger, glass["menu"]["menu"])
    return len(glass), len(menu) + len(panel), native, owned


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path, default=ARCHIVE)
    count, reference, status_gap, trigger_gap = verify(parser.parse_args().folder)
    print(
        f"Passed {count} Lightbox and {reference} SwiftUI states. "
        f"Menu gap {status_gap} pt below native status item, {trigger_gap} pt below toolbar trigger."
    )
