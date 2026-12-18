"""Shared gestures and accessibility checks for the calendar example on both desktops."""
from calendar import monthrange
import re

MONTHS = ("January", "February", "March")
DAY = re.compile(r"(January|February|March) (\d+), 2024")


def tap(x, y):
    return [("down", x, y), ("up", x, y)]


def swipe(start, end, y=166):
    return [("down", start, y), ("move", end, y), ("up", end, y)]


# Expected month, day with focus and visible selection at the end of a gesture.
# Ignore the focus owner during a mode switch. The two pickers have independent cursors.
JAN = (1, None, [31])
FEB = (2, 29, [])
MAR = (3, 31, [])
COMPACT = (2, 28, [], True)
GESTURES = [
    ([("initial",)], JAN),
    (swipe(264, 141), FEB),
    ([("down", 264, 166), ("move", 141, 166), ("move", 252, 166), ("up", 252, 166)], FEB),
    ([("down", 264, 166), ("move", 141, 166), ("cancel", 141, 166)], FEB),
    ([("down", 264, 166), ("move", 141, 166), ("down", 203, 215, 2),
      ("up", 141, 166), ("up", 203, 215, 2)], FEB),
    (swipe(264, 141), MAR),
    (swipe(264, 141), MAR),  # Last available month
    (tap(249, 29), FEB),  # Top left of Previous, outside the visible arrow
    (tap(90, 412), (2, None, [])),  # Mirror
    (swipe(141, 264), MAR),
    (swipe(264, 141), FEB),
    (tap(180, 210), FEB),  # Unavailable February 14
    ([("down", 244, 210), ("move", 248, 210), ("up", 248, 210)], FEB),
    (tap(242, 190), (2, 13, [13]), "calendar arrival 2024-02-13"),
    (tap(90, 412), (2, None, [13])),
    (tap(270, 412), (1, None, [3], True)),  # Switch to compact session dates
    (swipe(219, 176, 204), COMPACT),  # February 29 is unavailable for sessions
    (tap(153, 196), (2, 13, [13], True), "calendar sessions 2024-01-03 2024-02-13"),
    (swipe(219, 176, 204), (3, 13, [])),
    (swipe(176, 219, 204), (2, 13, [13], True)),
    (tap(161, 204), (2, 13, [], True), "calendar sessions 2024-01-03"),
]


def samples():
    prior = JAN
    for events, expected, *callbacks in GESTURES:
        for event in events[:-1]:
            yield event, prior
        yield events[-1], expected, *callbacks
        prior = expected


def snapshot(nodes):
    """Keep day names, enabled state, focus and selection, without window IDs."""
    days = {}
    for label, enabled, checked, focused in nodes:
        if not DAY.fullmatch(label):
            continue
        if label in days or checked not in (0, 1):
            raise ValueError((label, checked))
        days[label] = enabled, checked, focused
    return dict(days=sorted(days),
                disabled=sorted(n for n, row in days.items() if not row[0]),
                selected=sorted(n for n, row in days.items() if row[1]),
                focused=sorted(n for n, row in days.items() if row[2]))


def verify(stage, record, expected):
    month, focus, selection, *mode = expected
    compact = bool(mode and mode[0])

    def label(d):
        return f"{MONTHS[month-1]} {d}, 2024"

    labels = sorted(label(d) for d in range(1, monthrange(2024, month)[1]+1))
    blocked = ([label(14), label(29)] if compact else [label(14)]) if month == 2 else []
    if (record["days"] != labels or record["disabled"] != blocked
            or record["selected"] != sorted(map(label, selection))
            or (focus is not None and record["focused"] != [label(focus)])):
        raise ValueError((stage, expected, compact, record))
