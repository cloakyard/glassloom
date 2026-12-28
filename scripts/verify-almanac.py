#!/usr/bin/env python3
"""Read the two date selections from the painted calendars and check the Linux accessibility tree or Web controls."""
import argparse
import calendar
import datetime
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/interaction/almanac"
STEPS = [line.split(":")[0] for line in (ROOT/"ports/almanac.steps").read_text().splitlines()]
HELP = {"help", "keyboard"}
MENU = {"menu", "reopen", "find"}


def load(path):
    return json.loads(path.read_text())


def rgb(path):
    with Image.open(path) as image:
        out = image.convert("RGB")
        if "icc_profile" in image.info:
            profile = ImageCms.getOpenProfile(io.BytesIO(image.info["icc_profile"]))
            out = ImageCms.profileToProfile(out, profile, ImageCms.createProfile("sRGB"))
        return np.asarray(out)


def until(step, *changes):
    """Look up the most recent expected change, independently of the app."""
    for start, value in reversed(changes):
        if STEPS.index(step) >= STEPS.index(start):
            return value
    raise ValueError(step)


def expected(step):
    single = until(step, ("winter", 131), ("leap", 229), ("earlier", 227), ("first", 301),
                   ("commit", 315), ("february", 201), ("narrow", 205), ("spring", 430), ("reset", 131),
                   ("smallLeap", 229), ("smallEarlier", 227), ("smallFebruary", 201),
                   ("smallFirst", 301), ("smallCommit", 315), ("pickToday", 212))
    sessions = until(step, ("winter", [206, 221]), ("remove", [221]), ("add", [213, 221]),
                     ("extra", [213, 215, 221]), ("session", [213, 215, 221, 315]),
                     ("toggle", [213, 215, 216, 221, 315]), ("narrow", [213, 215, 216, 221]),
                     ("spring", [506, 521]), ("reset", [206, 221]), ("smallRemove", [221]))
    left = until(step, ("winter", 1), ("browse", 2), ("march", 3), ("return", 2),
                 ("cross", 3), ("previous", 2), ("spring", 4), ("reset", 1),
                 ("smallBrowse", 2), ("smallMarch", 3), ("today", 2))
    right = until(step, ("winter", 2), ("next", 3), ("retained", 2), ("spring", 5), ("reset", 2))
    return (left, [single]), (right, sessions)


def display_date(n):
    return datetime.date(2024, *divmod(n, 100))


def label(n):
    return display_date(n).strftime("%B %-d, %Y")


def desktop(step):
    return until(step, ("winter", False), ("desktop", True), ("expand", False))


def cell(step, panel, row, col):
    if desktop(step):
        return round(178 + panel*332 + (col-3)*18.5), 225 + row*18
    return 58 + panel*332 + col*40, 193 + row*38


def coordinates(step, panel, month, day):
    # Python's calendar uses Monday 0. The first layout shows Sunday first.
    sunday = not until(step, ("winter", False), ("week", True), ("reset", False))
    rtl = until(step, ("winter", False), ("mirror", True), ("reset", False))
    offset = (calendar.weekday(2024, month, 1) + sunday) % 7
    row, col = divmod(offset + day - 1, 7)
    return cell(step, panel, row, 6-col if rtl else col)


def selections(frame, step, panel, month, scale):
    # The accent fills the center of a selected control. A navigation ring
    # alone does not. Check unused slots too, including the sixth row.
    cells = {coordinates(step, panel, month, d): month*100+d
             for d in range(1, calendar.monthrange(2024, month)[1]+1)}
    chosen = []
    half, threshold = (8, 110) if desktop(step) else (14, 350)
    for row in range(6):
        for col in range(7):
            x, y = cell(step, panel, row, col)
            tile = frame[(y-half)*scale:(y+half)*scale, (x-half)*scale:(x+half)*scale]
            r, g, b = tile.astype(np.int16).transpose(2, 0, 1)
            area = ((b-r > 130) & (b > 180) & (g < 185)).sum()/scale**2
            if area > threshold:
                assert (x, y) in cells, (step, panel, x, y)
                chosen.append(cells[x, y])
    return sorted(chosen)


def check_days(actual, step):
    narrow = until(step, ("winter", False), ("narrow", True), ("spring", False))
    lo, hi, unavailable = (424, 615, {514, 528}) if step == "spring" else (124, 315, {214, 228})
    if narrow:
        lo, hi = 205, 224
    expected_tree = []
    for month, selected in expected(step):
        for d in range(1, calendar.monthrange(2024, month)[1]+1):
            n = month*100+d
            expected_tree.append((label(n), lo <= n <= hi and n not in unavailable, n in selected))
    assert actual == expected_tree, (step, len(actual), next(((a,b) for a,b in zip(actual,expected_tree) if a != b), None))


def expected_focus(step):
    focus = until(step, ("winter", "Winter studio"), ("browse", 229), ("march", 315), ("return", 229),
                  ("leave", "Previous month"), ("reenter", 229), ("back", 227), ("forward", 229),
                  ("cross", 301), ("last", 315), ("previous", 215), ("home", 201), ("remove", 206),
                  ("add", 213), ("skip", 215), ("next", 315), ("retained", 215), ("mirrored", 216),
                  ("help", "Done"), ("dismiss", "Calendar help"), ("keyboard", "Done"),
                  ("outside", "Calendar help"), ("menu", "Winter studio"), ("find", "Spring studio"),
                  ("reset", "Winter studio"), ("smallBrowse", 229), ("smallBack", 227),
                  ("smallHome", 201), ("smallEdge", 229), ("smallMarch", 301),
                  ("smallLast", 315), ("today", 212), ("smallRemove", 206))
    if isinstance(focus, int):
        focus = label(focus)
    return focus


def check_tree(row, step):
    assert not row["assisted"]
    controls = row["controls"]
    toggles = [n for n in controls if n["role"] == "toggle button"]
    assert [n["checked"] for n in toggles if n["name"] == "Desktop"] == [desktop(step)]
    days = [n for n in toggles if n["name"] != "Desktop"]
    assert sum(n["name"] == "Go to today" for n in controls) == (2 if desktop(step) else 0)
    actual = [(d["name"], d["enabled"], d["checked"]) for d in days]
    check_days(actual, step)
    assert [c["name"] for c in controls if c["role"] == "dialog"] == (["Calendar help"] if step in HELP else [])
    assert [c["name"] for c in controls if c["role"] == "menu item"] == (
        ["Winter studio", "Spring studio"] if step in MENU else [])
    focus = expected_focus(step)
    focused = [c["name"] for c in controls if c["focused"]]
    assert focused == [focus], (step, focused, focus)
    return focus


def check_web(row, step):
    # Read the browser's actual controls, including disabled days and the
    # single tab stop per grid. Native reader observations live separately.
    (left, arrival), (right, sessions) = expected(step)
    assert row["arrival"] == display_date(arrival[0]).isoformat(), step
    assert row["sessions"] == [display_date(day).isoformat() for day in sessions], step
    assert row["desktop"] == desktop(step)
    assert row["todayButtons"] == (2 if desktop(step) else 0)
    assert row["dialog"] == ("Calendar help" if step in HELP else None), step
    assert row["menu"] == (["Winter studio", "Spring studio"] if step in MENU else []), step
    assert row["title"] == ("Spring studio" if step == "spring" else "Winter studio"), step
    assert row["grids"] == [["Arrival", 1], ["Sessions", 1]], step
    assert row["focus"] == expected_focus(step), (step, row["focus"], expected_focus(step))
    check_days([tuple(day) for day in row["days"]], step)
    return row["focus"]


def replay(folder, host, scale, *, opaque=False, titlebar=32):
    mac = host == "mac"
    if host != "web":
        print(host, scale, flush=True)
    if mac:
        conditions = load(folder/"conditions.json")
        rows = [dict(state=k, title=title, windows=int(count), window=wid) for k, title, count, wid in
                (line.split("\t") for line in (folder/"windows.tsv").read_text().splitlines())]
    else:
        data = load(folder/"observations.json")
        rows = data["states"] if host == "windows" else data
    assert [r["state"] for r in rows] == STEPS
    if host != "web":
        assert len({r["window"] for r in rows}) == 1
    frames, result, focus = {}, {}, {}
    for row in rows:
        step = row["state"]
        if host != "web":
            assert row["title"] == "Almanac" and row["windows"] == 1, row["title"]
        if mac:
            info = conditions[step + ".png"]
            assert info["applicationActive"] and info["keyWindow"] and info["scale"] == scale
        elif host == "windows":
            assert row["dpi"] == 96 and row["size"] == [688, 484]
        else:
            focus[step] = check_web(row, step) if host == "web" else check_tree(row, step)
        frame = rgb(folder/(step+".png"))[titlebar * scale if mac else 0:]
        assert frame.shape == (484*scale, 688*scale, 3)
        frames[step] = frame
        found = []
        for panel, (month, selected) in enumerate(expected(step)):
            if panel and step in HELP:
                found.append(None)  # obscured by the Help popover
                continue
            picked = selections(frame, step, panel, month, scale)
            visible = [d for d in selected if d//100 == month]
            assert picked == visible, (host, scale, step, panel, picked, visible)
            found.append([display_date(n).isoformat() for n in picked])
        result[step] = dict(arrival=found[0], sessions=found[1])

    def difference(a, b, box):
        x, y, right, bottom = [i*scale for i in box]
        one, two = [frames[n][y:bottom, x:right].astype(np.int16) for n in (a,b)]
        return float((abs(one-two).max(2)>12).sum())/scale**2

    metrics = {}
    for name, box, a, b, minimum in [
        ("firstCalendar", (26, 91, 330, 413), "clear", "frost", 2000),
        ("secondCalendar", (358, 91, 662, 413), "clear", "frost", 2000),
        ("titleMenu", (20, 50, 122, 96), "menu", "cancel", 450),
        ("typeahead", (20, 50, 122, 96), "find", "reopen", 250),
        ("pointerHelp", (390, 68, 658, 230), "help", "dismiss", 5000),
        ("keyboardHelp", (390, 68, 658, 230), "keyboard", "outside", 5000),
        ("newTerm", (22, 12, 120, 40), "spring", "reset", 60),
    ]:
        value = difference(a, b, box)
        if opaque and a == "clear":
            assert value < 10, (host, name, "opaque surface changed", value)
        else:
            assert value > minimum, (host, name, value)
        metrics[name] = value
    for a, b in [("winter","reset"), ("last","limit"), ("dismiss","outside"), ("menu","reopen")]:
        assert difference(a,b,(24,88,664,416)) < 10, (host, a,b,difference(a,b,(24,88,664,416)))
    return dict(frames=len(rows), scale=scale, visibleDates=result, changedAreaPt2=metrics, focus=focus)


def center(mask, scale=1):
    # Remove isolated glyph pixels with the same color as the selection.
    y, x = np.where(mask)
    x, y = [(axis + .5) / scale - .5 for axis in (x, y)]
    assert x.size > 100 * scale**2
    inside = (abs(x - np.median(x)) < 11) & (abs(y - np.median(y)) < 11)
    assert inside.sum() > 100 * scale**2
    return [round(float(v[inside].mean() + .5), 2) for v in (x, y)]


def compare_swiftui(folder, dates, *, web=None, scale=1):
    native = folder / "swiftui"
    meta = load(native / "conditions.json")
    conditions = load(folder / "conditions.json")
    assert (meta["calendar"], meta["locale"], meta["timezone"]) == ("gregorian", "en_US", "UTC")
    report = {}
    for step, compact in [("winter", "desktop"), ("february", "smallFebruary"),
                          ("earlier", "smallEarlier"), ("leap", "smallLeap"),
                          ("first", "smallFirst"), ("commit", "smallCommit")]:
        date = meta["dates"][step]
        assert [date] == dates[step]["arrival"] == dates[compact]["arrival"]
        for frame in (() if web else (step, compact)):
            for key in ("os", "appearance", "scale", "keyWindow", "reduceTransparency", "increaseContrast", "reduceMotion"):
                assert conditions[frame + ".png"][key] == meta[key], (frame, key)
        # SwiftUI centers a compact graphical picker in the same 308 × 328 pt slot.
        # Find the dominant grey fill of the selected cell, excluding the header.
        ref = rgb(native / (step + ".png"))
        assert ref.shape == (328, 308, 3)
        y, x = np.where(ref.min(2) < 245)
        extent = [int(v.max() - v.min() + 1) for v in (x, y)]
        grid = ref[128:235, 88:221]
        grey = grid[:, :, 0]
        shade = np.bincount(grey[(grid.max(2) == grid.min(2)) & (grey > 183) & (grey < 240)]).argmax()
        cx, cy = center((grid == shade).all(axis=2))
        baseline = [round(cx + 88, 2), round(cy + 128, 2)]
        def selection(name, top):
            origin = 88 if web else 120
            slot = rgb((web or folder) / (name + ".png"))[origin*scale:(origin+328)*scale, 24*scale:332*scale]
            slot = slot.astype(np.int16)
            r, g, b = slot.transpose(2, 0, 1)
            mask = (b - r > 130) & (b > 180) & (g < 185)
            mask[:top*scale] = False
            return center(mask, scale)
        # Large selections have a larger radius. Their center still fits the
        # central sample, while the desktop dot is measured in full.
        large = selection(step, 87)
        desktop = selection(compact, 128)
        delta = [round(a - b, 2) for a, b in zip(desktop, baseline)]
        assert max(map(abs, delta)) < 4, (step, baseline, desktop)
        report[step] = dict(date=date, desktopFrame=compact, nativeBoundsPt=extent, swiftuiCenterPt=baseline,
                            largeCenterPt=large, desktopCenterPt=desktop, desktopOffsetPt=delta)
    return report


def verify(folder, host):
    if host=="linux":
        return {f"{name}/{scale}": replay(folder/name/str(scale), name, scale)
                for name in ("x11","wayland") for scale in (1,2)}
    result = replay(folder,host,1)
    if host == "mac":
        result["swiftui"] = compare_swiftui(folder, result["visibleDates"])
    return result


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    args=p.add_mutually_exclusive_group()
    args.add_argument("--web", nargs=3, metavar=("FOLDER", "SCALE", "MODE"))
    args.add_argument("--linux",type=Path)
    args.add_argument("--desktop",type=Path)
    args.add_argument("--write",action="store_true")
    opt=p.parse_args()
    if opt.web:
        path, factor, mode = opt.web
        folder, scale = Path(path), int(factor)
        assert scale in (1, 2) and mode in ("opaque", "webgpu")
        data = replay(folder, "web", scale, opaque=mode == "opaque")
        reference = compare_swiftui(ARCHIVE/"mac", data["visibleDates"], web=folder, scale=scale)
        print(json.dumps(dict(frames=data["frames"], focusChecks=len(data["focus"]),
                              changedAreaPt2=data["changedAreaPt2"],
                              desktopOffsetPt={r["date"]: r["desktopOffsetPt"] for r in reference.values()})))
    elif opt.linux:
        verify(opt.linux,"linux")
    elif opt.desktop:
        verify(opt.desktop,"mac" if (opt.desktop/"conditions.json").exists() else "windows")
    else:
        for name in ("linux","windows","mac"):
            folder=ARCHIVE/name
            data=verify(folder,name)
            summary=folder/"results.json"
            if opt.write:
                summary.write_text(json.dumps(data,indent=2)+"\n")
            else:
                assert data==load(summary),name
