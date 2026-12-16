"""Run the same direct contacts over virtualized list and table rows on each desktop."""
from dataclasses import dataclass, replace

from calendar_touch import tap


@dataclass(frozen=True)
class State:
    station: int = 0
    stations_open: bool = False
    clip: int = 0
    clips_open: bool = False
    moved: bool = False
    reversed: bool = False
    compact: bool = False
    scrolled: bool = False
    width: int = 201
    menu: str = ""


def drift(x, y, dx=0, dy=6):
    return [("down", x, y), ("move", x+dx, y+dy), ("up", x+dx, y+dy)]


def gestures(*, holds=True):
    s = State()
    yield [("initial",)], s
    yield tap(85, 33), s  # A section heading
    yield drift(110, 97), s  # Cross to the next station without triggering a pan
    yield drift(64, 80, 6, 0), s  # From the disclosure to the label
    s = replace(s, stations_open=True)
    yield tap(57, 80), s, "rows station 0 true"
    s = replace(s, station=2)
    yield tap(130, 121), s, "rows station 2 true"
    yield [("down", 110, 170), ("cancel", 110, 170)], s
    yield [("down", 110, 170), ("down", 340, 85, 2),
           ("up", 110, 170), ("up", 340, 85, 2)], s
    yield drift(345, 102), s
    yield drift(280, 80, -6, 0), s  # Into the table disclosure
    s = replace(s, clips_open=True)
    yield tap(270, 80), s, "rows clip 0 true manual"
    s = replace(s, clip=2)
    yield tap(335, 125), s, "rows clip 2 true manual"
    if holds:
        # A stationary hold opens actions without selecting the row. Lifting
        # over a command is inert until another gesture explicitly chooses it.
        yield [("down", 115, 167), ("hold", 115, 167), ("up", 115, 167)], replace(
            s, menu="Station 03"), "rows menu Station 3"
        yield tap(355, 215), s  # Dismiss over another row, without selecting it.
        yield [("down", 335, 171), ("hold", 335, 171),
               ("move", 381, 199), ("up", 381, 199)], replace(s, menu="Clip 03"), "rows menu Clip 3"
        s = replace(s, clip=3)
        yield tap(381, 199), s, "rows choose Clip 3"
        s = replace(s, clip=2)
        yield tap(335, 125), s, "rows clip 2 true manual"
    # Move the open branch as one unit, keeping its child selected.
    # Cancellation, a second finger and a drop on a child must all be inert.
    yield [("down", 535, 83), ("move", 535, 185), ("cancel", 535, 185)], s
    yield [("down", 535, 83), ("move", 535, 185), ("down", 341, 85, 2),
           ("up", 535, 185), ("up", 341, 85, 2)], s
    yield drift(535, 171, dy=-44), s
    s = replace(s, moved=True)
    move = drift(535, 83, dy=102)
    if holds:
        move.insert(1, ("hold", 535, 83))
    yield move, s, "rows move 1"
    s = replace(s, moved=False)
    yield drift(535, 83, dy=56), s, "rows move 3"
    yield drift(432, 30, 6, 0), s  # Across a column divider
    yield tap(435, 30), s
    s = replace(s, reversed=True)
    yield tap(477, 42), s, "rows clip 2 true seconds-asc"
    s = replace(s, clip=20)
    yield tap(333, 83), s, "rows clip 20 true seconds-asc"
    s = replace(s, reversed=False)
    yield tap(477, 42), s, "rows clip 20 true seconds-desc"
    s = replace(s, compact=True)
    yield tap(102, 311), s, "rows spacing false"
    yield drift(334, 67), s
    s = replace(s, clip=3)
    yield tap(334, 105), s, "rows clip 3 true seconds-desc"
    s = replace(s, compact=False)
    yield tap(102, 311), s, "rows spacing true"
    s = replace(s, scrolled=True)
    yield drift(342, 240, 0, -88), s
    s = replace(s, clip=4)
    yield tap(342, 123), s, "rows clip 4 true seconds-desc"
    yield [("down", 443, 31), ("move", 481, 31), ("cancel", 481, 31)], s
    yield [("down", 435, 31), ("move", 400, 31), ("down", 360, 125, 2),
           ("up", 435, 31), ("up", 360, 125, 2)], s
    s = replace(s, width=225)
    yield [("down", 443, 31), ("move", 491, 31), ("move", 467, 31),
           ("up", 467, 31)], s, "rows clip 4 true seconds-desc"


def samples(*, holds=True):
    prior = State()
    for events, expected, *callbacks in gestures(holds=holds):
        for event in events[:-1]:
            if event[0] == "hold" and expected.menu:
                prior = expected
                yield event, prior, *callbacks
                callbacks = []
                continue
            sample = prior
            if event[0] == "move":
                if events[0][2] == 31:
                    sample = replace(prior, width=prior.width + event[1] - events[0][1])
                elif expected.scrolled:
                    sample = expected
            yield event, sample
        yield events[-1], expected, *callbacks
        prior = expected


def verify(stage, nodes, expected, *, windows=False):
    items = {label: (node["height"], node["enabled"]) for label, node in nodes.items()
             if node.get("role") == ("MenuItem" if windows else "AXMenuItem")}
    commands = ["Select " + expected.menu, "Clear selection"] if expected.menu else []
    if items != dict.fromkeys(commands, (44, True)):
        raise ValueError((stage, "menu items", commands, items))
    if expected.menu:
        # UI Automation exposes only the active modal subtree. The first
        # sample after dismissal checks the selection underneath it.
        return
    # Check the first four complete rows and the selected row IDs.
    if nodes["Clips"]["width"] != expected.width:
        raise ValueError((stage, "first column", expected.width, nodes["Clips"]))
    for key, prefix, chosen, opened in (
            ("Stations", "Station", expected.station, expected.stations_open),
            ("Clips", "Clip", expected.clip, expected.clips_open)):
        rows = nodes[key]
        visible = rows["visible"]
        ids = [1, 2, 3, 4] if opened else [1, 3, 4, 5]
        if key == "Clips":
            if expected.moved:
                ids = [3, 1, 2, 4]
            elif expected.reversed:
                ids = [20, 19, 18, 17]
            elif expected.scrolled:
                ids = [3, 4, 5, 6]
        names = [f"{prefix} {i:02}" for i in ids]
        label = f"{prefix} {chosen:02}"
        selected = [label] if label in visible else []
        height = (32 if key == "Stations" else 24) if expected.compact else 44
        if (visible[:4] != names or rows["height"] != height
                or rows["selected"] != selected or len(set(visible)) != len(visible)):
            raise ValueError((stage, key, names, height, selected, rows))
        if not windows and rows["role"] != "AXOutline":
            raise ValueError((stage, key, rows))


if __name__ == "__main__":
    import json
    print(json.dumps([[event, s.station, s.stations_open, s.clip, s.clips_open,
                       s.reversed, s.compact, 3 if s.moved else (20 if s.reversed else 1), bool(s.menu)] for event, s, *_ in samples()]))
