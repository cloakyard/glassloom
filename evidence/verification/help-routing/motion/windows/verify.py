"""Replay Almanac's popover column and dismissal log on Windows at 96 DPI."""
import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def require(ok, action):
    if not ok:
        raise ValueError(action)


def grade(steps, events):
    require(list(steps) == ["open", "close", "keyboard", "outside", "reverse"], "action order")
    require(events == ["Calendar help", "Dismiss Escape", "Calendar help", "Dismiss Outside",
                       "Calendar help", "Dismiss Escape"], "unexpected activation or dismissal")
    closed, opened = steps["open"][0][1:], steps["open"][-1][1:]
    require(closed[0] > opened[0] and closed[1] > opened[1], "no visible Help change")
    spans = {}
    for action, rows in steps.items():
        opening = action in ("open", "keyboard")
        first = closed if opening or action == "reverse" else opened
        last = opened if opening else closed
        require(rows[0] == [0, *first] and rows[-1][0] >= 550, action)
        require(rows[-2][1:] == rows[-1][1:] == last, action)
        require(all(a[0] < b[0] for a, b in zip(rows, rows[1:])), action)
        for column in (1, 2):
            values = [row[column] for row in rows]
            if action == "reverse":
                turn = values.index(min(values))
                require(opened[column-1] < values[turn] < closed[column-1], action)
                require(rows[turn][0] >= 85 and 2 <= turn < len(rows)-3, action)
                require(values[:turn+1] == sorted(values[:turn+1], reverse=True)
                        and values[turn:] == sorted(values[turn:]), action)
            else:
                require(values == sorted(values, reverse=opening), action)
        if action != "reverse":
            # Compare against the recorded Windows endpoints. The red sum is
            # a measure of visual change in this column, not physical opacity.
            samples = [(t, (v-first[1])/(last[1]-first[1])) for t, _, v in rows]
            require(len({v for _, v in samples if 0 < v < 1}) >= 3, action)
            low, high = [next(t for t, v in samples if v >= q) for q in (.1, .9)]
            require(0 < low < high < 550, action)
            spans[action] = high - low
    return spans


def verify(folder):
    steps = json.loads((folder / "steps.json").read_text(encoding="utf-8-sig"))
    if (folder / "app.log").is_file():
        lines = (folder / "app.log").read_text(encoding="utf-8-sig").splitlines()
        events = [s for s in lines if s == "Calendar help" or s.startswith("Dismiss ")]
    else:
        events = json.loads((folder / "events.json").read_text())
    return grade(steps, events)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path, default=HERE)
    print("Verified interrupted Help and sampled 10–90% intervals in ms", verify(parser.parse_args().folder))
