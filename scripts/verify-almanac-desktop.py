#!/usr/bin/env python3
"""Compare the Almanac selections, help and title menu on all desktop hosts."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import runpy

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/verification/almanac/desktop"


def plan():
    steps = []
    for line in (ROOT / "ports/almanac.steps").read_text().splitlines():
        name, title, scale, action = line.split(":")
        assert title == "Almanac" and scale == "1"
        action = {"tab": "Tab", "shift-tab": "shift-Tab"}.get(action, action)
        steps.append(f"{name} {action.replace(',', ' ')}".rstrip())
    return [dict(mode="almanac", width=688, height=484, almanac=True, steps=steps)]


def inputs():
    # The desktop comparison samples settled Help content and returned focus.
    transitions = {"help", "dismiss", "keyboard", "outside"}
    return "\n".join(step.replace("Tab", "tab").replace(" ", ":")
                     + (":wait:240" if step.split()[0] in transitions else "")
                     for step in plan()[0]["steps"])


def capture(out):
    import control_replay
    control_replay.capture(out, "almanac", inputs())


MODEL = runpy.run_path(str(ROOT / "scripts/verify-almanac.py"))
REFERENCE = ROOT / "evidence/interaction/apple-27/catalog/0.3/sequence"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def references():
    result = {}
    for device in ("iPhone", "iPad"):
        data = read(REFERENCE / f"{device}.json")
        screenshots = read(REFERENCE / f"{device}-states.json")["attempts"][0]["compared"]
        for theme in ("light", "dark"):
            mode = data["modes"][theme]
            for test, control in (("testDates", "MultiDatePicker"), ("testToolbarMenus", "ToolbarTitleMenu")):
                assert control in data["plan"][test]["targets"]
                assert mode["tests"][test] == "Passed"
                condition = mode["conditions"][test]
                assert condition["appearance"] == theme and condition["os"].startswith("Version 27.")
                assert mode["status"] == 0 and not condition["reduceMotion"]
                assert not condition["reduceTransparency"] and not condition["increaseContrast"]
                scale = condition["scale"]
                tag, title = (("date", "Picked multiple dates") if test == "testDates"
                              else ("menu", "Title menu"))
                path = ARCHIVE.parent / "swiftui" / f"{device}-{theme}-{tag}.png"
                original, = [r for r in screenshots if r["appearance"] == theme
                             and r["state"] == f"{test} {title}.png"]
                assert sha256(path.read_bytes()).hexdigest() == original["pngSHA256"][0]
                image = MODEL["rgb"](path)
                h, w = image.shape[:2]
                assert (h, w) == (condition["height"] * scale, condition["width"] * scale)
                if tag == "date":
                    # December 15 is one column before the center in these captures.
                    x, y = w // 2 - 52 * scale, h // 2 + (34 if device == "iPhone" else 28) * scale
                    rx = 29 * scale
                    cell = image[y-rx:y+rx, x-rx:x+rx]
                    mask = cell.max(2) < 75 if theme == "light" else cell.min(2) > 180
                    rows, cols = np.where(mask)
                    diameter = [round(float(np.ptp(axis) + 1) / scale, 2) for axis in (cols, rows)]
                    assert all(43 <= v <= 44 for v in diameter), (device, theme, diameter)
                    assert 1300 < mask.sum() / scale**2 < 1450
                else:
                    # A text-free column crosses the top and bottom glass rims.
                    y = (72 if device == "iPhone" else 32) * scale
                    column = image[y:y + 80 * scale, int(.55 * w)]
                    on = column.min(1) < 244 if theme == "light" else column.max(1) > 11
                    extent = round(float(np.ptp(np.flatnonzero(on)) + 1) / scale, 2)
                    assert 50 <= extent <= 66, (device, theme, extent)
            result[f"{device}/{theme}"] = dict(os=condition["os"], selectionPt=diameter,
                                                 singleActionMenuHeightPt=extent)
    return result


def binding(step):
    (_, arrival), (_, sessions) = MODEL["expected"](step)
    until = MODEL["until"]
    return dict(arrival=arrival[0], sessions=sessions, spring=step == "spring",
                monday=until(step, ("winter", False), ("week", True), ("reset", False)),
                mirrored=until(step, ("winter", False), ("mirror", True), ("reset", False)),
                limited=until(step, ("winter", False), ("narrow", True), ("spring", False)),
                strength=until(step, ("winter", .5), ("clear", 0.), ("frost", 1.), ("reset", .5)),
                desktop=MODEL["desktop"](step), help=step in MODEL["HELP"])


def check_peers(step, peers, host):
    # AppKit can enumerate the second month first after a page change.
    # Key days by calendar *and* date, including when the months coincide.
    positions = {}
    for panel, (month, _) in enumerate(MODEL["expected"](step)):
        for day in range(1, 32):
            code = 100 * month + day
            try:
                label = MODEL["label"](code)
            except ValueError:
                break
            positions[panel, label] = MODEL["coordinates"](step, panel, month, day)
    days, focus, items = {}, [], []
    for peer in peers:
        name = peer["label" if host == "mac" else "name"]
        if peer.get("focused"):
            focus.append(name)
        if peer["role"] in {"menu item", "AXMenuItem", "MenuItem"}:
            items.append(name)
        if not name or not name.endswith(", 2024"):
            continue
        x, y, w, h = peer["frame" if host == "mac" else "bounds"]
        key = (int(x + w/2 > 344), name)
        assert key in positions and key not in days, (step, key)
        tx, ty = positions[key]
        assert abs(x + w/2 - tx) <= 1 and abs(y + h/2 - ty) <= 1, (step, key, peer, tx, ty)
        size = 16 if MODEL["desktop"](step) else 30
        assert abs(w - size) <= 1 and abs(h - size) <= 1, (step, key, w, h)
        selected = peer["value" if host == "mac" else "selected"]
        days[key] = (name, peer["enabled"], selected)
    if host == "windows" and step in MODEL["MENU"]:
        # The open popup replaces background controls in the UIA tree.
        assert not days and [p["role"] for p in peers] == ["Menu", "MenuItem", "MenuItem"]
    else:
        assert positions.keys() == days.keys(), (step, positions.keys() - days.keys())
        MODEL["check_days"]([days[k] for k in positions], step)
    assert items == (["Winter studio", "Spring studio"] if step in MODEL["MENU"] else []), (step, items)
    target = [MODEL["expected_focus"](step)]
    if host == "mac":
        # With keyboard navigation off AppKit leaves Tab on the day.
        # A pointer-opened menu borrows focus and returns it to the prior owner.
        if step == "leave":
            target = [MODEL["label"](229)]
        if step in ("menu", "reopen"):
            target = []
        if step in ("cancel", "spring", "reset", "desktop"):
            target = ["Calendar help"]
    assert focus == target, (host, step, focus, target)
    return len(days)


def grade(folder, host):
    rows = read(folder / "states.json")
    scale = 2 if host == "mac" else 1
    assert [r["step"] for r in rows] == MODEL["STEPS"]
    frames, cells, grids = {}, 0, 0
    for row in rows:
        step = row["step"]
        actual = row["state" if host == "mac" else "status"]
        assert actual == binding(step), (host, step, actual, binding(step))
        cells += check_peers(step, row["ax" if host == "mac" else "peers"], host)
        image = row.get("image", step + ".png")
        assert image in {name + ".png" for name in MODEL["STEPS"]}
        frame = MODEL["rgb"](folder / image)
        assert frame.shape == (484 * scale, 688 * scale, 3)
        for panel, (month, selected) in enumerate(MODEL["expected"](step)):
            if panel and step in MODEL["HELP"]:
                continue  # Help covers the sessions calendar.
            got = MODEL["selections"](frame, step, panel, month, scale)
            assert got == [d for d in selected if d // 100 == month], (host, step, panel, got)
            grids += 1
        if step in ("menu", "cancel", "reopen", "find", "help", "dismiss", "keyboard",
                    "outside", "clear", "frost", "spring", "reset"):
            frames[step] = frame
    changes = {}
    for a, b, box, minimum in [
        ("menu", "cancel", (20, 50, 122, 96), 450),
        ("find", "reopen", (20, 50, 122, 96), 250),
        ("help", "dismiss", (390, 68, 658, 230), 5000),
        ("keyboard", "outside", (390, 68, 658, 230), 5000),
        ("spring", "reset", (22, 12, 120, 40), 60),
        ("clear", "frost", (358, 91, 662, 413), 2000),
    ]:
        x, y, right, bottom = (v * scale for v in box)
        first, second = (frames[k][y:bottom, x:right].astype(np.int16) for k in (a, b))
        area = float((abs(first - second).max(2) > 12).sum()) / scale**2
        assert area > minimum, (host, a, b, area)
        changes[a] = area
    return dict(states=len(rows), dayPeers=cells, visibleGrids=grids, changedAreaPt2=changes)


def verify(root):
    result = dict(swiftUI=references())
    for theme in ("light", "dark"):
        result["mac/" + theme] = grade(root / "mac" / theme, "mac")
    for host in ("windows", "ubuntu"):
        details = read(root / host / "host.json")
        if host == "windows":
            assert details["os"] == "Windows 11" and details["build"] and details["dpi"] == 96
        else:
            assert details["os"].startswith("Ubuntu") and details["machine"] == "aarch64"
            assert details["backend"] == "x11" and details["scale"] == 1
        result[host] = grade(root / host / "almanac", host)
    return result


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions to check captures.")
    parser = argparse.ArgumentParser(description=__doc__)
    command = parser.add_mutually_exclusive_group()
    command.add_argument("--plan", type=Path)
    command.add_argument("--mac", type=Path)
    command.add_argument("--captures", type=Path, default=ARCHIVE)
    args = parser.parse_args()
    if args.plan:
        args.plan.write_text(json.dumps(plan(), indent=2) + "\n")
    elif args.mac:
        capture(args.mac.resolve())
    else:
        print(json.dumps(verify(args.captures), indent=2))
