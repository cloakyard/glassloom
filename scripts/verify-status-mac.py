"""Regrade the Mac system status item against a live SwiftUI menu and window."""

import argparse
import json
from pathlib import Path

ARCHIVE = Path(__file__).resolve().parents[1] / "evidence/verification/status-mac"
MENU = ("menu", "skip", "again", "scan", "toggle")
SCANNER = MENU + (
    "right-menu", "return-menu", "active-menu", "switch-source", "switch-enter", "switch-scan"
)
TABLET = (
    "tablet-menu", "tablet-photo", "tablet-sketch", "stale-menu", "stale-photo",
    "retain-photo", "new-sketch",
)
OFFLINE = (
    "offline", "stale-enter", "disconnect", "offline-menu", "offline-down",
    "offline-enter", "hold-offline",
)
CAMERA = (
    "reconnect", "reconnect-enter", "reconnect-photo", "hold-menu", "hold-photo",
    "hold-online", "release-photo", "handoff-menu", "handoff-photo", "handoff",
    "camera-menu", "camera-photo",
)
STATUS_MENUS = SCANNER + TABLET + OFFLINE + CAMERA
INLINE_MENUS = ("inline-menu", "inline-scan")
SELECTIONS = {
    "skip": "Scan Document",
    "scan": "Scan Document",
    "inline-scan": "Scan Document",
    "tablet-photo": "Take Photo",
    "tablet-sketch": "Add Sketch",
    "stale-photo": "Take Photo",
    "reconnect-photo": "Take Photo",
    "retain-photo": "Take Photo",
    "new-sketch": "Add Sketch",
    "switch-scan": "Scan Document",
    "hold-photo": "Take Photo",
    "handoff-photo": "Take Photo",
    "handoff": "Take Photo",
    "camera-photo": "Take Photo",
}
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
    ("activate-lightbox", "owner"),
    ("active-menu", "click"),
    ("active-leave", "escape"),
    ("inline-menu", "space"),
    ("inline-scan", "down"),
    ("inline-leave", "escape"),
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
SOURCES = [
    ("back-to-owner", "owner"),
    ("menu-mode", "v"),
    ("leave-owner", "peer"),
    ("tablet-menu", "click"),
    ("tablet-photo", "down"),
    ("tablet-sketch", "down"),
    ("sketched", "sketch"),
    ("stale-menu", "click"),
    ("stale-photo", "down"),
    ("offline", "Offline"),
    ("stale-enter", "enter"),
    ("reconnect", "Camera"),
    ("reconnect-enter", "enter"),
    ("reconnect-photo", "down"),
    ("retain-photo", "Tablet"),
    ("new-sketch", "down"),
    ("switch-source", "Scanner"),
    ("switch-enter", "enter"),
    ("switch-scan", "down"),
    ("disconnect", "Offline"),
    ("offline-leave", "escape"),
    ("offline-menu", "click"),
    ("offline-down", "down"),
    ("offline-enter", "enter"),
    ("offline-cancel", "escape"),
    ("online", "Camera"),
    ("hold-menu", "click"),
    ("hold-photo", "hold"),
    ("hold-offline", "Offline"),
    ("hold-online", "Camera"),
    ("release-photo", "release"),
    ("fresh-photo", "photo"),
    ("handoff-menu", "click"),
    ("handoff-photo", "down"),
    ("handoff", "Inspector"),
    ("handoff-enter", "enter"),
    ("restore", "Capture"),
    ("camera-menu", "click"),
    ("camera-photo", "down"),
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
        + SOURCES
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
    foreground = None
    for name, row in glass.items():
        if row["input"] in ("peer", "owner"):
            foreground = row["input"]
        assert row["front"] == foreground, name
        assert ("detached" in row) == (name in DETACHED + STATUS_MENUS), name
        assert row["Capture"] == trigger and row["window"] == glass["initial"]["window"]
        focus = ["AXButton", "Inspector" if name == "handoff-enter" else "Capture"]
        if name in STATUS_MENUS + INLINE_MENUS:
            focus = (
                ["AXMenuItem", SELECTIONS[name]]
                if name in SELECTIONS
                else ["AXMenu", "Capture"]
            )
        if name in DETACHED:
            focus = panel["advance" if name == "advance" else "panel"]["focus"]
            assert row["detached"] == panel["panel"]["window"], name
        if name in INLINE:
            focus = ["AXButton", "Done" if name == "inline-advance" else "Next device"]
        assert row["focus"] == focus, (name, row)
    for group, wanted in ((menu, MENU), (glass, STATUS_MENUS + INLINE_MENUS)):
        for name, row in group.items():
            assert ("menu" in row) == (name in wanted), name
            if name not in wanted:
                continue
            assert row["commands"] == ["Take Photo", "Scan Document", "Add Sketch"]
            enabled = [False, True, False]
            if name in TABLET:
                enabled = [True, False, True]
            if name in OFFLINE:
                enabled = [False, False, False]
            if name in CAMERA:
                enabled = [True, False, False]
            assert row["enabled"] == enabled, name
            assert row["selected"] == ([SELECTIONS[name]] if name in SELECTIONS else []), name
            assert row["menu"][2:] == menu["menu"]["menu"][2:]
            if name in INLINE_MENUS:
                assert row["menu"] == glass["inline-menu"]["menu"]
            else:
                assert row["menu"] == menu["menu"]["menu"], name
                if group is glass:
                    assert row["detached"] == row["menu"], name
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
        "style\tTablet\tStandard\t1",
        "Contour study\tTablet\tStandard\t2",
        "device\tOffline\tStandard\t2",
        "device\tCamera\tStandard\t2",
        "device\tTablet\tStandard\t2",
        "device\tScanner\tStandard\t2",
        "device\tOffline\tStandard\t2",
        "device\tCamera\tStandard\t2",
        "device\tOffline\tStandard\t2",
        "device\tCamera\tStandard\t2",
        "Delta survey\tCamera\tStandard\t3",
    ]
    assert (folder / "panel-owner.tsv").read_text().splitlines() == [
        "registered\tScanner\tStandard\t0",
        "style\tScanner\tStandard\t0",
    ]
    for kind in ("menu", "panel"):
        closed = json.loads((folder / f"{kind}-close.json").read_text())
        assert closed["detached"] == glass[kind]["detached"] and closed["status"] == status
        assert closed["windowsAfter"] == 0 and closed["itemAfter"] is False
        assert closed["peerFrontAfter"] is True
    native = below(status, menu["menu"]["menu"])
    owned = below(trigger, glass["inline-menu"]["menu"])
    return len(glass), len(menu) + len(panel), native, owned


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path, default=ARCHIVE)
    count, reference, status_gap, trigger_gap = verify(parser.parse_args().folder)
    print(
        f"Passed {count} Lightbox and {reference} SwiftUI states. "
        f"Both status menus open {status_gap} pt below Capture. Toolbar gap {trigger_gap} pt. "
        "Both owner teardowns passed."
    )
