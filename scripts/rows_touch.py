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
    pair_first: bool = False
    reversed: bool = False
    compact: bool = False
    scrolled: bool = False
    coast: str = ""
    width: int = 201
    menu: str = ""
    # The cursor can be on a deselected row. Ordinary taps select just the cursor.
    members: tuple[int, ...] | None = None

    @property
    def selection(self):
        return self.members if self.members is not None else ((self.clip,) if self.clip else ())


def hold(y):
    return [("down", 335, y), ("hold", 335, y), ("up", 335, y)]


def drift(x, y, dx=0, dy=6):
    return [("down", x, y), ("move", x+dx, y+dy), ("up", x+dx, y+dy)]


def gestures(*, desktop=False):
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
    # A stationary hold opens actions without selecting the row. Lifting
    # over a command is inert until another gesture explicitly chooses it.
    yield [("down", 115, 167), ("hold", 115, 167), ("up", 115, 167)], replace(
        s, menu="Station 03"), "rows menu Station 3"
    yield tap(355, 215), s  # Dismiss over another row, without selecting it.
    yield [("down", 335, 154), ("hold", 335, 154),
           ("move", 381, 181), ("up", 381, 181)], replace(s, menu="Clip 03"), "rows menu Clip 3"
    s = replace(s, clip=3)
    yield tap(381, 181), s, "rows choose Clip 3"
    s = replace(s, clip=2)
    yield tap(335, 125), s, "rows clip 2 true manual"

    # Hold the same row twice. The second menu must offer removal. Cancel
    # a contact between them and verify both rows stay selected.
    yield hold(154), replace(s, menu="Clip 03"), "rows menu Clip 3"
    s = replace(s, clip=3, members=(2, 3))
    yield tap(381, 225), s, "rows Add Clip 3 {2, 3}"
    # Clip 02 belongs to 01. Dragging 03 must not move just the root.
    yield drift(535, 171, dy=-101), s
    yield [("down", 335, 83), ("cancel", 335, 83)], s
    yield hold(154), replace(s, menu="Clip 03"), "rows menu Clip 3"
    s = replace(s, members=(2,))
    yield tap(381, 225), s, "rows Remove Clip 3 {2}"

    # The removed row is still the anchor. A backwards range includes
    # the child of the expanded folder, then Clear removes every member.
    yield hold(83), replace(s, menu="Clip 01"), "rows menu Clip 1"
    s = replace(s, clip=1, members=(1, 2, 3))
    yield tap(381, 198), s, "rows Range Clip 1 {1, 2, 3}"
    yield hold(83), replace(s, menu="Clip 01"), "rows menu Clip 1"
    s = replace(s, clip=0, members=None)
    yield tap(381, 242), s, "rows choose Clip 0"
    s = replace(s, clip=2)
    yield tap(335, 125), s, "rows clip 2 true manual"
    # Select siblings in reverse. Pulling the non-cursor grip must move
    # both in source order, and leave the open folder and child together.
    s = replace(s, clip=4)
    yield tap(335, 214), s, "rows clip 4 true manual"
    yield hold(154), replace(s, menu="Clip 03"), "rows menu Clip 3"
    s = replace(s, clip=3, members=(3, 4))
    yield tap(381, 225), s, "rows Add Clip 3 {3, 4}"
    yield drift(535, 214, dy=-89), s  # Hit the child, never reparent.
    yield [("down", 535, 214), ("move", 535, 70), ("cancel", 535, 70)], s
    yield [("down", 535, 214), ("move", 535, 70), ("down", 341, 85, 2),
           ("up", 535, 70), ("up", 341, 85, 2)], s
    s = replace(s, pair_first=True)
    yield drift(535, 214, dy=-144), s, "rows move [3, 4]"
    s = replace(s, pair_first=False)
    yield drift(535, 83, dy=102), s, "rows move [3, 4]"
    s = replace(s, clip=2, members=None)
    yield tap(335, 125), s, "rows clip 2 true manual"
    # Move the open branch as one unit, keeping its child selected.
    # Cancellation, a second finger and a drop on a child must all be inert.
    yield [("down", 535, 83), ("move", 535, 185), ("cancel", 535, 185)], s
    yield [("down", 535, 83), ("move", 535, 185), ("down", 341, 85, 2),
           ("up", 535, 185), ("up", 341, 85, 2)], s
    yield drift(535, 171, dy=-44), s
    s = replace(s, moved=True)
    yield [("down", 535, 83), ("hold", 535, 83),
           ("move", 535, 185), ("up", 535, 185)], s, "rows move 1"
    s = replace(s, moved=False)
    yield drift(535, 83, dy=56), s, "rows move 3"
    yield drift(432, 30, 6, 0), s  # Across a column divider
    yield tap(435, 30), s
    s = replace(s, reversed=True)
    yield tap(477, 42), s, "rows clip 2 true seconds-asc"
    s = replace(s, clip=20)
    yield tap(333, 83), s, "rows clip 20 true seconds-asc"
    yield hold(154), replace(s, menu="Clip 18"), "rows menu Clip 18"
    s = replace(s, clip=18, members=(18, 19, 20))
    yield tap(381, 269), s, "rows Range Clip 18 {18, 19, 20}"
    s = replace(s, clip=20, members=None)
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


    if desktop:
        # Each short burst travels only 160 pt under the finger. Reaching
        # either end requires movement after release. Catch the second fling
        # over Station 03, then make sure a later deliberate tap still works.
        s = replace(s, scrolled=False, coast="bottom")
        yield [("fling", 340, 240, -80)], s
        s = replace(s, coast="caught")
        yield [("catch", 340, 80, 80)], s
        yield [("still", 0, 0)], s
        yield [("fling", 340, 80, 80)], replace(s, coast="top")
        yield tap(115, 167), replace(s, coast="", station=3), "rows station 3 true"


def samples(*, desktop=False):
    prior = State()
    for events, expected, *callbacks in gestures(desktop=desktop):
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


class FlingPositionError(ValueError):
    """Only a complete, structurally valid table at the wrong fling endpoint."""

    def __init__(self, stage, *details):
        super().__init__((stage, *details))
        self.stage = stage


def verify(stage, nodes, expected, *, windows=False):
    items = {label: (node["height"], node["enabled"]) for label, node in nodes.items()
             if node.get("role") == ("MenuItem" if windows else "AXMenuItem")}
    commands = ["Select " + expected.menu, "Clear selection"] if expected.menu else []
    if expected.menu.startswith("Clip "):
        target = int(expected.menu.split()[1])
        commands.append("Remove from selection" if target in expected.selection else "Add to selection")
        if expected.clip:
            commands.append("Select range")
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
            if expected.pair_first:
                ids = [3, 4, 1, 2]
            elif expected.moved:
                ids = [3, 1, 2, 4]
            elif expected.reversed:
                ids = [20, 19, 18, 17]
            elif expected.coast == "bottom":
                ids = [17, 18, 19, 20]
            elif expected.coast == "caught":
                # The exact number of frames before the catch is variable.
                first = int(visible[0].split()[1])
                if not 6 <= first <= 13:
                    raise ValueError((stage, "catch missed the moving table", visible))
                ids = range(first, first + 4)
            elif expected.scrolled:
                ids = [3, 4, 5, 6]
        names = [f"{prefix} {i:02}" for i in ids]
        members = expected.selection if key == "Clips" else (chosen,)
        labels = {f"{prefix} {i:02}" for i in members}
        selected = [name for name in visible if name in labels]
        height = (32 if key == "Stations" else 24) if expected.compact else 44
        if not windows and rows["role"] != "AXOutline":
            raise ValueError((stage, key, rows))
        if (rows["height"] != height or rows["selected"] != selected
                or len(set(visible)) != len(visible) or len(visible) < 4):
            raise ValueError((stage, key, names, height, selected, rows))
        if visible[:4] != names:
            if key == "Clips" and expected.coast in ("bottom", "top"):
                # Only an intact intermediate viewport can reflect a stopped
                # fling. A missing or reordered item is an independent defect.
                order = [f"Clip {i:02}" for i in range(1, 21)]
                if visible[0] in order:
                    offset = order.index(visible[0])
                    if visible == order[offset:offset + len(visible)]:
                        raise FlingPositionError(stage, key, names, height, selected, rows)
            raise ValueError((stage, key, names, height, selected, rows))


if __name__ == "__main__":
    import json
    print(json.dumps([[event, s.station, s.stations_open, s.clip, s.clips_open,
                       s.reversed, s.compact, 3 if s.moved or s.pair_first else (20 if s.reversed else 1), bool(s.menu),
                       s.selection, [3, 4, 1, 2] if s.pair_first else
                       ([1, 2, 3, 4] if s.members in ((3, 4), (2, 3)) else [])] for event, s, *_ in samples()]))
