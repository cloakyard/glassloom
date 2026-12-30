"""Regrade visible Dispatch grip and backdrop samples from a 96 DPI Windows client."""
import argparse
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
REST = {"open": 350, "maximum": 70, "minimum": 350, "stationary": 70, "close": -1,
        "catch390": 176, "close390": -1, "catch375": 176, "close375": -1, "reverse": -1}


def require(test, detail):
    if not test:
        raise ValueError(detail)


def monotone(xs, rising):
    return all((b >= a if rising else b <= a) for a, b in zip(xs, xs[1:]))


def pickup(rows, trigger, stationary):
    t, at, _, _ = trigger
    # Mouse-down follows a screen read. Measure the center once it stops moving.
    hold = [y for ms, y, red, _ in rows if t + 315 <= ms < t + 340 and red == 155]
    require(len(set(hold)) == 1, "Missing settled hold")
    held = hold[0]
    require(all(y == held for ms, y, _, _ in rows if t + 60 <= ms < t + 340), "Drifting hold")
    pointer = at - 8 if stationary else at
    require(abs(held - pointer) <= 14, "Grip left the hit area")
    moved = [y for ms, y, _, _ in rows if t + 460 <= ms < t + 480]
    if stationary:
        require(125 < at < 180 and 123 < held < 263, "Pickup was not nearest the middle stop")
        require(moved and all(y == held for y in moved), "Stationary press moved before release")
    else:
        require(held > 350 and trigger[2] > 155, "Missed entry before backdrop settled")
        require(moved and all(abs((y - held) - (245 - pointer)) <= 1 for y in moved),
                "Grip failed to follow pointer displacement")
    return held


def grade(report):
    require(report["dpi"] == 96 and re.fullmatch(r"\d{5}\.\d+", report["build"]), "Windows host")
    require(re.fullmatch("[A-F0-9]{64}", report["sha256"]), "Missing binary digest")
    require(list(report["steps"]) == list(REST), "Unexpected action order")
    previous = -1
    holds = {}
    for action, end in REST.items():
        rows = report["steps"][action]
        require(rows[0] == [0, previous, 242 if previous == -1 else 155, -1], action)
        require(rows[-1][0] >= 950 and rows[-1][1:3] == [end, 242 if end == -1 else 155], action)
        require(all(a[0] < b[0] for a, b in zip(rows, rows[1:])), action)
        visible = [y for _, y, _, _ in rows if y != -1]
        red = [r for _, _, r, _ in rows]
        require(len(set(visible)) >= 6 and 70 <= min(visible) <= max(visible) < 512, action)
        issued = [row for row in rows if row[3] >= 0]
        interrupted = action.startswith("catch") or action in ("stationary", "reverse")
        require(bool(issued) == interrupted, action)
        if issued:
            t = issued[0][0]
            require(all(mark == (t if ms >= t else -1) for ms, _, _, mark in rows), action)
        if action == "reverse":
            turn = visible.index(min(visible))
            tint = red.index(min(red))
            require(350 < min(visible) <= issued[0][1] <= 482 and 155 < min(red) < 242, action)
            require(turn >= 2 and len(visible) - turn >= 3, action)
            require(monotone(visible[:turn+1], False) and monotone(visible[turn:], True), action)
            require(monotone(red[:tint+1], False) and monotone(red[tint:], True), action)
        else:
            closing = action.startswith("close")
            require(monotone(red, closing), action)
            require(monotone(visible, closing or action == "minimum"), action)
            if issued:
                holds[action] = pickup(rows, issued[0], action == "stationary")
        previous = end
    return holds


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("steps", nargs="?", type=Path, default=HERE / "steps.json")
    report = json.loads(parser.parse_args().steps.read_text(encoding="utf-8-sig"))
    print("Verified ten actions including interrupted Escape. Held centers", grade(report))
