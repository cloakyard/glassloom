#!/usr/bin/env python3
"""Compare graphical single-day pickers against the macOS 27 SwiftUI control."""
import argparse
from itertools import accumulate
import json
import runpy
from pathlib import Path

import numpy as np
from PIL import Image

import calendar_touch

if not __debug__:
    raise RuntimeError("Run without -O so all assertions execute")

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = ROOT / "evidence/verification/date-picker"
OLD = ROOT / "evidence/interaction/almanac"
a = runpy.run_path(str(HERE / "verify-almanac.py"))
load, rgb = a["load"], a["rgb"]
DATES = dict(winter=131, february=201, earlier=227, eve=228, leap=229, first=301, commit=315, limit=315, narrow=205)
PAIRS = dict(winter="desktop", february="smallFebruary", earlier="smallEarlier",
             leap="smallLeap", first="smallFirst", commit="smallCommit")
STEPS = [*PAIRS, *PAIRS.values(), "browse", "march", "return", "back", "cross", "last", "limit",
         "narrow", "clear", "frost", "reset", "smallBrowse", "smallMarch"]


def iso(n):
    return a["display_date"](n).isoformat()


def write(folder, name, data):
    (folder / name).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def extract_mac(folder):
    # Keep the Arrival slots only. 27.3.1 has 33 pt of title chrome.
    result = a["replay"](folder, "mac", 2, titlebar=33)
    dest = OUT / "mac"
    dest.mkdir(exist_ok=True)
    info = load(folder / "conditions.json")
    assert all(row == info["winter.png"] for row in info.values())
    write(dest, "conditions.json", info["winter.png"])
    write(dest, "results.json", result)
    for step in STEPS:
        slot = rgb(folder / (step + ".png"))[242:898, 48:664]
        Image.fromarray(slot).save(dest / (step + ".png"))


def center(slot, scale, native=False):
    assert slot.shape == (328*scale, 308*scale, 3)
    grid = slot[128*scale:235*scale, 88*scale:221*scale].astype(np.int16)
    r, g, b = grid.transpose(2, 0, 1)
    if native:
        # Disabled dates use a darker gray than the inactive selection.
        shade = np.bincount(r[(r == g) & (g == b) & (r > 200) & (r < 240)]).argmax()
        assert 200 < shade < 240
        mask = (grid == shade).all(axis=2)
    else:
        mask = (b-r > 130) & (b > 180) & (g < 185)
    x, y = a["center"](mask, scale)
    return np.array([x + 88, y + 128])


def reference():
    folder = OUT / "swiftui"
    meta = load(folder / "conditions.json")
    assert meta["os"].startswith("Version 27.") and meta["scale"] == 2 and not meta["visible"]
    rows = meta["rows"]
    assert [r["name"] for r in rows] == list(DATES)
    points = {}
    for row in rows:
        key = row["name"]
        assert row["role"] == "AXDateTimeArea" and row["focused"]
        assert row["size"] == [138.5, 148]
        assert row["right"] == (key in ("leap", "first", "limit"))
        assert row["before"] == iso(dict(leap=228, first=229).get(key, DATES[key]))
        assert all(row[field] == iso(DATES[key]) for field in ("accessible", "binding", "immediate", "control"))
        assert (row["min"], row["max"]) == ((iso(205), iso(224)) if key == "narrow" else (iso(124), iso(315)))
        point = center(rgb(folder / (key + ".png")), 2, native=True)
        day = a["display_date"](DATES[key])
        col = (day.weekday() + 1) % 7
        week = (day.day - 1 + ((col - day.day + 1) % 7)) // 7
        assert max(abs(point - [154 + (col-3)*18.5, 137 + 18*week])) < 4, (key, point)
        points[key] = point
    return points


def compare(points, name, slot, scale):
    offset = center(slot, scale) - points[name]
    assert max(abs(offset)) < 4, (name, offset)
    return np.round(offset, 2).tolist()


def board(folder, scale, points, mac=False):
    def slot(step):
        frame = rgb(folder / (step + ".png"))
        if mac:
            return frame
        assert frame.shape == (484*scale, 688*scale, 3)
        return frame[88*scale:416*scale, 24*scale:332*scale]

    frames = {s: slot(s) for s in STEPS}
    for step, image in frames.items():
        assert image.shape == (328*scale, 308*scale, 3)
        (month, selected), _ = a["expected"](step)
        board = np.pad(image, ((88*scale, 0), (24*scale, 0), (0, 0)))
        chosen = a["selections"](board, step, 0, month, scale)
        assert chosen == [n for n in selected if n//100 == month], (folder, step, chosen)
    def changed(x, y):
        return (abs(frames[x].astype(np.int16) - frames[y]).max(2) > 12).sum() / scale**2
    assert changed("last", "limit") < 10
    assert changed("clear", "frost") > 2000
    assert changed("winter", "reset") < 10
    return {name: compare(points, name, frames[small], scale) for name, small in PAIRS.items()}


def contacts():
    mac = load(ROOT / "evidence/interaction/touch/macos/touch.json")["studies"]["calendar"]
    windows = load(ROOT / "evidence/windows/arm64/desktop/contacts/calendar/calendar.json")
    releases = {end - 1 for end in accumulate(len(events) for events, *_ in calendar_touch.GESTURES)}
    for i, ((event, expected, *callbacks), row) in enumerate(zip(calendar_touch.samples(), mac, strict=True)):
        assert row["action"] == list(event) and row["callbacks"] == callbacks
        calendar_touch.verify(i, row["accessibility"], expected)
        if i in releases:
            calendar_touch.verify(i, windows["initial" if not i else f"release-{i}"], expected)
    assert len(windows) == len(calendar_touch.GESTURES)


def web(engine, points):
    folder = OUT / "web" / engine
    report = load(folder / "report.json")
    assert report["engine"] == engine
    keys = ["winter", "leap", "first", "commit", "narrow"]
    expected = [(size, key) for size in ("desktop", "large") for key in keys]
    offsets = {}
    for row, (size, key) in zip(report["rows"], expected, strict=True):
        assert (row["size"], row["name"]) == (size, key)
        assert row["focus"] == row["binding"] == iso(DATES[key])
        assert row["selected"] == [row["focus"]]
        assert row["changes"] == [iso(n) for n in [229, 301, 315][:keys.index(key)]]
        if key == "narrow":
            assert (row["first"], row["last"]) == (iso(205), iso(224))
        if size == "desktop":
            offsets[key] = compare(points, key, rgb(folder / (key + ".png")), 2)
    return offsets


def check():
    points = reference()
    contacts()
    mac = OUT / "mac"
    conditions = load(mac / "conditions.json")
    assert conditions["os"] == load(OUT / "swiftui/conditions.json")["os"]
    assert conditions["keyWindow"] and conditions["applicationActive"] and conditions["scale"] == 2
    assert not conditions["reduceTransparency"] and not conditions["reduceMotion"]
    results = load(mac / "results.json")
    assert results["frames"] == 60 and results["changedAreaPt2"]["firstCalendar"] > 2000
    for step in a["STEPS"]:
        (month, selected), _ = a["expected"](step)
        assert results["visibleDates"][step]["arrival"] == [iso(n) for n in selected if n//100 == month]
    rows = {"mac": board(mac, 2, points, True), "windows": board(OLD / "windows", 1, points)}
    for session in ("wayland", "x11"):
        for scale in (1, 2):
            folder = OLD / "linux" / session / str(scale)
            for step, row in zip(a["STEPS"], load(folder / "observations.json"), strict=True):
                assert row["state"] == step
                a["check_tree"](row, step)
            rows[f"{session}-{scale}"] = board(folder, scale, points)
    live = load(ROOT / "evidence/web/almanac.json")["chromium"]["light1x"]
    assert live["renderer"].startswith("WebGPU") and live["frames"] == live["focusChecks"] == 60
    assert live["changedAreaPt2"]["firstCalendar"] > 2000
    for engine in ("chromium", "webkit", "firefox"):
        rows[engine] = web(engine, points)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extract-mac", type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    if args.extract_mac:
        extract_mac(args.extract_mac)
    rows = check()
    if args.write:
        write(OUT, "offsets.json", rows)
    assert rows == load(OUT / "offsets.json")
    for host, offsets in rows.items():
        print(host, len(offsets), "dates, maximum absolute axis offset", abs(np.array(list(offsets.values()))).max())
