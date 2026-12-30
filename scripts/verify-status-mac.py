"""Regrade the Mac system status item against a live SwiftUI menu and window."""

import argparse
import json
from pathlib import Path

ARCHIVE = Path(__file__).resolve().parents[1] / "evidence/verification/status-mac"
MENU = ("menu", "skip", "again", "scan", "toggle")
PANEL = ("panel", "advance", "reopen", "toggle-panel", "outside")
DETACHED = PANEL + ("active-panel", "wrap", "refreshed")
INLINE = ("inline-panel", "inline-advance", "inline-wrap")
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
    ("active-panel", "click"),
    ("active-cancel", "escape"),
    ("inline-panel", "space"),
    ("inline-advance", "tab"),
    ("inline-wrap", "tab"),
    ("inline-cancel", "escape"),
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
    plan = (
        INITIAL
        + COMMANDS
        + SWITCH
        + DETAILS[:2]
        + [("wrap", "tab")]
        + DETAILS[2:4]
        + [("refreshed", "cycle")]
        + DETAILS[4:]
    )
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
    peer = False
    for name, row in glass.items():
        peer = name == "switch" or peer
        assert row["front"] == ("peer" if peer or row["input"] == "peer" else "owner"), name
        assert ("detached" in row) == (name in DETACHED), name
        assert row["Capture"] == trigger and row["window"] == glass["initial"]["window"]
        focus = ["AXButton", "Capture"]
        if name in MENU + ("right-menu", "return-menu"):
            focus = (
                ["AXMenuItem", "Scan Document"]
                if name in ("skip", "scan")
                else ["AXMenu", "Capture"]
            )
        if name in DETACHED:
            focus = panel["advance" if name == "advance" else "panel"]["focus"]
            assert row["detached"] == panel["panel"]["window"], name
        if name in INLINE:
            focus = ["AXButton", "Done" if name == "inline-advance" else "Next device"]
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
    for group, wanted in ((panel, PANEL), (glass, DETACHED + INLINE)):
        for name, row in group.items():
            assert ("Done" in row) == ("Next device" in row) == (name in wanted), name
            if name not in wanted:
                continue
            if group is panel:
                assert row["window"][2:] == [288, 162]
                assert row["focus"] == ["AXWindow", ""]
                below(status, row["window"])
            for label in ("Done", "Next device"):
                anchor = "inline-panel" if name in INLINE else "panel"
                assert row[label] == group[anchor][label]
                x, y, w, h = row.get("detached", row["window"])
                bx, by, bw, bh = row[label]
                # The fixture adds two lines of device information. Compare
                # control widths, heights and leading edges relative to the panel.
                ref = panel["panel"]
                assert abs(bw - ref[label][2]) <= 0.5 and bh == ref[label][3]
                if "detached" in row:
                    assert bx - x == ref[label][0] - ref["window"][0]
                assert (
                    min(bw, bh) > 0 and x <= bx <= x + w - bw and y <= by <= y + h - bh
                )
    assert (folder / "menu.log").read_text().splitlines() == ["Scan Document"]
    assert (folder / "actions.tsv").read_text().splitlines() == [
        "registered\tScanner\tStandard\t0",
        "Field record\tScanner\tStandard\t1",
        "style\tScanner\tStandard\t1",
        "device\tTablet\tStandard\t1",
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
