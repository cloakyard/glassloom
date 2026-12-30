"""Verify Ubuntu grip, backdrop and Help readbacks, plus retained AT-SPI focus summaries."""
import argparse
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent


def read(name):
    return json.loads((HERE / (name + ".json")).read_text())


def require(test, label):
    if not test:
        raise ValueError(label)


def controls(inputs):
    dispatch, almanac = read("dispatch-grade"), read("almanac-grade")
    sheets, dates = inputs["dispatch"], inputs["almanac"]
    require(len(sheets) == dispatch["states"] == 68, "Dispatch states")
    require(sum(sheet and not cover for _, _, sheet, cover, _ in sheets)
            == dispatch["sheetFrames"] == 32, "Visible sheets")
    require(sum(row[3] for row in sheets) == dispatch["coverFrames"] == 5, "Reader")
    require(dispatch["maxHeightErrorPt"] <= 1 and dispatch["swipeTrays"] == 5, "Dispatch grade")
    trips = {row[0]: row[1:] for row in sheets}
    for command in ("interrupt escape", "late release", "maximum end", "ignored release"):
        require(trips[command] == ["Trip details", True, False, 456], command)
    require(trips["reader space"] == ["Trip reader", True, True, 350], "Reader focus")
    for command in ("back escape", "return invoke Back"):
        require(trips[command] == ["Read full", True, False, 350], command)
    for command in ("dismiss escape", "backdrop 320 98"):
        require(trips[command][:3] == ["A field guide to tide pools", False, False], command)
    require(len(dates) == almanac["states"] == 60, "Almanac states")
    require(sum(row[3] for row in dates) == almanac["dayPeers"] == 3513, "Day peers")
    require(sum(2 - row[2] for row in dates) == almanac["visibleGrids"] == 118, "Grids")
    changes = almanac["changedAreaPt2"]
    require(changes["help"] == changes["keyboard"] > 5000, "Help pane")
    help_rows = {row[0]: row[1:3] for row in dates}
    for command in ("help 670 26", "keyboard space"):
        require(help_rows[command] == ["Done", True], command)
    for command in ("dismiss escape", "outside 288 456"):
        require(help_rows[command] == ["Calendar help", False], command)


def trigger(rows):
    first = next(ms for ms, _, _, issued in rows if issued >= 0)
    require(all(mark == (first if ms >= first else -1) for ms, _, _, mark in rows), "Trigger")
    return first


def grip(rows, end, name):
    centers = [y for _, y, _, _ in rows if y != -1]
    require(len(set(centers)) >= 4 and 70 <= min(centers) <= max(centers) < 512, name)
    require(rows[-1][1:3] == [end, 242 if end == -1 else 155], name + " rest")
    return centers


def held(rows, pointer, dragged):
    t = trigger(rows)
    lock = {y for ms, y, r, _ in rows if t + 300 < ms < t + 340 and r == 155}
    require(len(lock) == 1, "Missing held sample")
    y = lock.pop()
    require(abs(y - pointer) <= 14, "Lost grip")
    require(all(c == y for ms, c, _, _ in rows if t + 90 < ms < t + 340), "Grip drift")
    at_release = [c for ms, c, _, _ in rows if t + 455 <= ms < t + 480]
    change = 245 - pointer if dragged else 0
    require(at_release and all(abs(c - y - change) <= 1 for c in at_release), "Grip displacement")
    return y


def sheets(steps, holds):
    for key, end in (("open", 350), ("maximum", 70), ("minimum", 350), ("close", -1),
                     ("close390", -1), ("close375", -1)):
        path = grip(steps[key], end, key)
        require(path == sorted(path, reverse=key in ("open", "maximum")), key + " direction")
    for key in ("catch390", "catch375"):
        rows = steps[key]
        grip(rows, 176, key)
        t = trigger(rows)
        y, red = next((y, r) for ms, y, r, _ in rows if ms == t)
        require(350 < y <= int(key[5:]) and 155 < red < 242, "Catch during entry")
        require(held(rows, y, True) > 350, "Late grip")
    rows = steps["reverse"]
    path = grip(rows, -1, "reverse")
    turn = path.index(min(path))
    require(trigger(rows) < 250 and 350 < path[turn] < 482, "Missed reversal")
    require(0 < turn < len(path)-2 and path[:turn+1] == sorted(path[:turn+1], reverse=True)
            and path[turn:] == sorted(path[turn:]), "Escape direction")
    require(155 < min(r for _, _, r, _ in rows) < 242, "Backdrop reached full opacity")
    rows = holds["press"]
    grip(rows, 350, "press")
    t = trigger(rows)
    pointer = next(y for ms, y, _, _ in rows if ms == t)
    require(held(rows, pointer, False) > 350, "Opening hold")
    rows = holds["aim70"]
    grip(rows, 70, "End")
    require(70 <= trigger(rows) <= 90 and 123 < held(rows, 145, False) < 263,
            "Stationary grip must resume toward the committed upper stop")


def help_motion(report, reduced):
    require(report["reduced"] is reduced, "Help motion preference")
    require(report["dismissals"] == ["Escape", "Outside", "Escape"], "Dismissals")
    steps = report["steps"]
    off, on = steps["open"][0][2], steps["open"][-1][2]
    require(off - on > 3000, "Help area did not change")
    for key, start, end in (("open", off, on), ("keyboard", off, on), ("close", on, off),
                            ("outside", on, off), ("reverse", off, off)):
        values = [r[2] for r in steps[key]]
        require((values[0], values[-1]) == (start, end), key + " Help endpoints")
        if reduced:
            require(set(values) == {off, on}, key + " animated with reduced motion")
        else:
            require(len(set(values)) >= 4, key + " missing intermediate values")
    reverse = steps["reverse"]
    require(85 <= trigger(reverse) <= 100, "Help interruption")
    if not reduced:
        require(on < min(r[2] for r in reverse) < off - 1000, "Help flashed full or never opened")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--motion", type=Path, help="Use fresh run.sh motion traces with saved desktop summaries")
    motion = parser.parse_args().motion

    def traces(case):
        if motion is None:
            return read(case)
        folder = motion / case
        report = json.loads((folder / "steps.json").read_text())
        if case in ("almanac", "reduced"):
            log = (folder / "app.log").read_text().splitlines()
            report["dismissals"] = [line.split()[1] for line in log if line.startswith("Dismiss ")]
        return report

    inputs = read("inputs")
    controls(inputs)
    host = inputs["host"]
    require(host["os"].startswith("Ubuntu") and host["machine"] == "aarch64"
            and host["backend"] == "x11" and host["display"] == "Xvfb"
            and host["scale"] == 1 and host["input"] == "xdotool"
            and "lvp_icd" in host["driver"], "Ubuntu CPU Vulkan")
    dispatch, holds, normal, reduced = map(traces, ("dispatch", "holds", "almanac", "reduced"))
    for report in (dispatch, holds, normal, reduced):
        require(all(report[k] == v for k, v in host.items() if k != "backend"), "Host mismatch")
        require(re.fullmatch("[a-f0-9]{64}", report["sha256"]), "Binary identity")
        for key, rows in report["steps"].items():
            require(rows[0][0] == 0 and rows[-1][0] >= 950 and
                    all(a[0] < b[0] for a, b in zip(rows, rows[1:])), key + " sample times")
    require(dispatch["sha256"] == holds["sha256"] and normal["sha256"] == reduced["sha256"],
            "Mismatched builds")
    sheets(dispatch["steps"], holds["steps"])
    help_motion(normal, False)
    help_motion(reduced, True)
    print("Ubuntu ARM verified sheet pickup, interruption, Help and reduced Help motion. "
          "Checked retained summaries for 68 Dispatch and 60 Almanac inputs.")


if __name__ == "__main__":
    main()
