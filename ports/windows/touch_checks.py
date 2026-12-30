"""Independent pixel, accessibility and callback checks for Win32 contacts.

This module deliberately has no Windows dependencies. Run it against the
captured frames on any platform with Pillow.
"""
import argparse
from dataclasses import replace
import json
import sys
from pathlib import Path

from PIL import Image

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
import calendar_touch
import rows_touch
import targets_touch
import edit_touch

MENU = json.loads((REPO / "reference/interaction/menu-touch.json").read_text())
COLUMN, ROW = "Column width", "Row height"
# Expected leading sizes in logical pixels, with the focused resize axis.
SPLITS = {
    "initial": (199.5, 103.5, None),
    "outside": (199.5, 103.5, None),
    "parallel": (199.5, 103.5, None),
    "column-preview": (231.5, 103.5, COLUMN),
    "column-cancel": (199.5, 103.5, COLUMN),
    "column-limit": (287, 103.5, COLUMN),
    "column-reverse": (231.5, 103.5, COLUMN),
    "column-release": (231.5, 103.5, COLUMN),
    "row-preview": (231.5, 68.5, ROW),
    "row-escape": (231.5, 103.5, ROW),
    "row-limit": (231.5, 48, ROW),
    "row-release": (231.5, 68.5, ROW),
    "second-preview": (191.5, 68.5, COLUMN),
    "second-cancel": (231.5, 68.5, COLUMN),
    "late-release": (231.5, 68.5, COLUMN),
    "keyboard": (239.5, 68.5, COLUMN),
}

# Thumb position, committed TogglePattern value and enabled state. An
# in-progress switch drag previews one side without publishing a change.
SWITCH = {
    "initial": (False, False, True),
    "vertical": (False, False, True),
    "preview": (True, False, True),
    "reversed": (False, False, True),
    "unchanged": (False, False, True),
    "before-escape": (True, False, True),
    "escape": (False, False, True),
    "before-second": (True, False, True),
    "second-finger": (False, False, True),
    "drag-on": (True, True, True),
    "space-off": (False, False, True),
    "space-on": (True, True, True),
    "tap-off": (False, False, True),
    "before-disable": (True, False, True),
    "disabled": (False, False, False),
    "blocked": (False, False, False),
    "finish-preview": (True, False, False),
    "finish-on": (True, True, False),
    "mouse-off": (False, False, True),
    "ax-focus": (False, False, True),
    "keyboard-on": (True, True, True),
}


def rule(profile):
    # The divider is a single grey pixel, blue-grey when keyboard focus is visible.
    colors = [(229, 229, 229), (137, 186, 239)]
    positions = [i for i, rgb in enumerate(profile)
                 if any(max(abs(a-b) for a, b in zip(rgb, color)) <= 3 for color in colors)]
    assert len(positions) == 1, ("divider pixels", positions)
    return positions[0]


def check_split(stage, image, nodes):
    width, height, focus = SPLITS[stage]
    assert image.size == (448, 352)
    # Sample away from the actual contact and the center grip.
    boundaries = (rule(image.getpixel((x, 28)) for x in range(24, 424)),
                  rule(image.getpixel((48, y)) for y in range(128, 336)))
    assert set(nodes) == {COLUMN, ROW}
    for name, expected, edge, orientation, size, limits in (
        (COLUMN, width, boundaries[0], 1, [7, 88], [88, 287, 8]),
        (ROW, height, boundaries[1], 2, [400, 7], [48, 143, 8]),
    ):
        node = nodes[name]
        assert abs(expected-edge) <= .5, (stage, name, expected, edge)
        assert node["value"] == expected and node["focused"] == (name == focus), (stage, node)
        assert node["enabled"] and not node["read_only"] and node["limits"] == limits
        assert node["orientation"] == orientation and node["size"] == size and node["role"] == "splitter"
    return boundaries


def check_switch(stage, image, node):
    right, checked, enabled = SWITCH[stage]
    assert image.size == (360, 200)
    # Reduced motion leaves a white thumb over the colored track, including
    # while held. Measure its whole central span independently of UI Automation.
    span = [x for x in range(150, 210) if min(image.getpixel((x, 100))) >= 245]
    assert span and span == list(range(span[0], span[-1]+1)), (stage, "thumb", span)
    center = (span[0] + span[-1] + 1) / 2
    assert abs(center - (189 if right else 171)) <= 1, (stage, center)
    assert node["toggle"] == int(checked) and node["enabled"] == enabled, (stage, node)
    assert node["size"] == [54, 24], (stage, node)
    focused = enabled and stage not in ("initial", "vertical", "mouse-off")
    assert node["focused"] == focused, (stage, node)
    return center


def verify_menu(folder):
    frames = json.loads((folder/"observations.json").read_text())["states"]
    expected = {"initial": False}
    commands = []
    down = set()
    for index, (event, opened, *actions) in enumerate(MENU[1:], 1):
        phase, _, _, *contact = event
        finger = contact[0] if contact else 1
        if phase == "down":
            down.add(finger)
        elif phase in ("up", "cancel"):
            down.remove(finger)
            if not down:
                expected[f"release-{index}"] = opened
        commands.extend(actions)
    assert not down and [f["state"] for f in frames] == list(expected)
    for frame in frames:
        stage = frame["state"]
        rows = [n for n in frame["automation"]["controls"] if n["role"] == "MenuItem"]
        labels = ["Depth contours", "Currents", "Soundings", "Reset view"] if expected[stage] else []
        assert sorted(n["name"] for n in rows) == sorted(labels), (stage, rows)
        for node in rows:
            assert node["enabled"] == node["invoke"] == (node["name"] != "Currents"), (stage, node)
            assert node["rect"][3] == 44, (stage, node)
    actual = [line for line in (folder/"app.log").read_text().splitlines() if line.startswith("menu choose ")]
    assert actual == commands, ("menu callbacks", actual)
    print("menu", len(frames), "UIA states,", len(actual), "callbacks")


def check_coast(folder, stage, previous, action):
    """Compare the rendered body independently of cached UIA row providers."""
    def body(name):
        with Image.open(folder / f"{name}.png") as frame:
            return frame.convert("RGB").crop((224, 56, 584, 281))

    before, after = body(previous), body(stage)
    if action[0] == "still":
        if before.tobytes() != after.tobytes():
            raise ValueError((stage, "table kept moving after the catch"))
        return

    # The 225 pt body leaves 3 pt above and below a 60 pt thumb.
    # At 96 DPI the endpoints are 159 px apart along its track.
    ys = [y for y in range(after.height) if max(after.getpixel((351, y))) < 175]
    if len(ys) != 60 or ys[-1] - ys[0] != 59:
        raise ValueError((stage, "missing or broken scrollbar thumb", ys))
    if action[0] == "catch":
        if not 3 < ys[0] < 162:
            raise ValueError((stage, "thumb did not stop partway", ys[0]))
    elif ys[0] != (162 if action[3] < 0 else 3):
        raise ValueError((stage, "thumb did not reach its endpoint", ys[0]))
    # Ignore the scrollbar itself when checking that the cells moved.
    cells = (10, 0, 336, after.height)
    if before.crop(cells).tobytes() == after.crop(cells).tobytes():
        raise ValueError((stage, "table cells did not move"))


def verify_collection(folder, gestures, check):
    name = folder.name
    states = json.loads((folder/f"{name}.json").read_text())
    index = 0
    commands = []
    for events, expected, *callbacks in gestures:
        index += len(events)
        stage = "initial" if index == 1 else f"release-{index - 1}"
        check(stage, states[stage], expected)
        if events[0][0] in ("catch", "fling", "still"):
            previous = f"release-{index-2}"
            if events[0][0] == "still" and states[stage] != states[previous]:
                raise ValueError((stage, "rows changed after catch", states[stage]))
            check_coast(folder, stage, previous, events[0])
        commands.extend(callbacks)
    log = (folder/"app.log").read_text().splitlines()
    prefix = "playback" if name == "touch_targets" else name
    actual = [line for line in log if line.startswith(prefix + " ")]
    assert actual == commands and len(states) == len(gestures), (actual, commands)
    print(name, len(states), "UIA states,", len(actual), "callbacks")


def verify_handles(image, field, start, end):
    # The focus ring uses a different blue. A caret is at most two pixels
    # wide while a selection knob spans most of its eight-pixel diameter.
    width, height = image.size
    pixels = image.convert("RGB").load()

    def accent(r, g, b):
        return r < 24 and abs(g - 122) < 16 and b > 237

    knobs = []
    for y in range(height):
        xs = [x for x in range(width) if accent(*pixels[x, y])]
        if len(xs) < 6:
            continue
        if not knobs or knobs[-1][-1][0] < y - 1:
            knobs.append([])
        knobs[-1].append((y, sum(xs) / len(xs)))
    if field == "code" or start == end:
        assert not knobs, (field, start, end, knobs)
        return
    # Use the 96 DPI study's line grid. The selection must start above
    # the first selected line and end below the last, including after rollback.
    top, bottom = (77, 91) if field == "title" else (154, 178 if end == 19 else 198)
    assert len(knobs) == 2, (field, start, end, knobs)
    for rows, expected in zip(knobs, (top, bottom)):
        assert len(rows) >= 3 and abs(sum(y for y, _ in rows)/len(rows) - expected) <= 2, rows
    assert knobs[0][0][1] < knobs[1][0][1], knobs


def verify_edit(folder):
    frames = json.loads((folder/"ranges.json").read_text())
    changes = []
    focus = {"title": "Trail name", "route": "Route", "code": "Gate code"}
    contacts = set()
    for index, (event, state, *updates) in enumerate(edit_touch.samples()):
        changes.extend(updates)
        slot = event[3] if len(event) == 4 else 1
        if event[0] == "down":
            contacts.add(slot)
        if event[0] not in ("up", "cancel"):
            continue
        contacts.remove(slot)
        if contacts:
            continue
        frame = frames.pop(str(index))
        field, start, end = state.split()
        assert frame["focus"] == focus[field], (index, frame)
        with Image.open(folder / f"release-{index}.png") as image:
            verify_handles(image, field, int(start), int(end))
        assert frame["password"] == dict(protected=True, has_text_pattern=False,
                                         has_value_pattern=False, children=0), (index, frame)
        if field == "title":
            data = "Cafe\u0301 trail".encode("utf-16-le")
            selected = data[2*int(start):2*int(end)].decode("utf-16-le")
            assert (frame["start_utf16"], frame["selected"]) == (int(start), selected), (index, frame)
    actual = [line for line in (folder/"app.log").read_text().splitlines() if line.startswith("selection ")]
    assert not frames and actual == changes, (frames, actual, changes)
    print("touch_edit", len(changes), "selection changes and protected password")


PEN_SELECTIONS = {
    "word": ("title", 0, 5, "Cafe\u0301"),
    "restored": ("title", 0, 5, "Cafe\u0301"),
    "title": ("title", 0, 11, "Cafe\u0301 trail"),
    "line": ("route", 12, 19, "Visible"),
    "lines": ("route", 12, 42, "Visible at dawn\nReturn by noon"),
    "protected": ("code", 0, 5, None),
}


def check_pen_selection(stage, image, frame):
    field, start, end, selected = PEN_SELECTIONS[stage]
    assert frame["focus"] == {"title": "Trail name", "route": "Route", "code": "Gate code"}[field], frame
    if selected is not None:
        assert (frame["start_utf16"], frame["selected"]) == (start, selected), frame
    assert frame["password"] == dict(protected=True, has_text_pattern=False,
                                     has_value_pattern=False, children=0), frame
    if field == "code":
        # A protected range with just a caret has the same UIA properties
        # and no handles. Check for the selection fill above the masked glyphs.
        strip = image.convert("RGB").crop((26, 268, 58, 271))
        selected_pixels = sum(n for n, (r, g, b) in strip.getcolors(96)
                              if b > 235 and b-g > 20 and g-r > 15)
        assert selected_pixels >= 72, (stage, "missing protected selection fill", selected_pixels)
    verify_handles(image, field, start, end)
    return field, start, end


def verify_rollback(folder, initial, cancelled, committed, region):
    # A callback can finish before the final redraw. Require the original
    # pixels on cancellation and a visible change on the same successful drag.
    def read(stage):
        with Image.open(folder / f"{stage}.png") as image:
            return image.convert("RGB").crop(region).tobytes()
    baseline = read(initial)
    assert read(cancelled) == baseline, (folder, cancelled, "preview still visible")
    assert read(committed) != baseline, (folder, committed, "missing final redraw")


def verify_pen(root):
    folder = root / "rows"
    states = json.loads((folder / "rows.json").read_text())
    expanded = rows_touch.State(clips_open=True)
    child = replace(expanded, clip=2)
    moved = replace(child, moved=True)
    resized = replace(moved, width=225)
    expected = {"initial": rows_touch.State(), "expanded": expanded, "child": child, "cancelled": child,
                "moved": moved, "width-restored": moved, "width": resized,
                "station": replace(resized, station=3)}
    assert states.keys() == expected.keys()
    # Match the clip list and column header independently of the station list.
    verify_rollback(folder, "child", "cancelled", "moved", (224, 56, 584, 281))
    verify_rollback(folder, "moved", "width-restored", "width", (224, 12, 584, 56))
    for stage, wanted in expected.items():
        rows_touch.verify(stage, states[stage], wanted, windows=True)
    actions = [s for s in (folder / "app.log").read_text().splitlines() if s.startswith("rows ")]
    assert actions == ["rows clip 0 true manual", "rows clip 2 true manual", "rows move 1",
                       "rows clip 2 true manual", "rows station 3 false"], actions

    folder = root / "touch_edit"
    verify_rollback(folder, "word", "restored", "title", (16, 64, 380, 108))
    frames = json.loads((folder / "ranges.json").read_text())
    changes = [s for s in (folder / "app.log").read_text().splitlines() if s.startswith("selection ")]
    assert changes == ["selection code 0 5", "selection title 0 5", "selection title 0 11",
                       "selection title 0 5", "selection title 0 11",
                       "selection route 12 19", "selection route 12 42"], changes
    for stage in PEN_SELECTIONS:
        with Image.open(folder / f"{stage}.png") as image:
            check_pen_selection(stage, image, frames.pop(stage))
    assert not frames
    print("pen", len(states), "row states,", len(actions), "callbacks and", len(changes), "selection changes")


def verify(root):
    if (root / "pen").is_dir():
        verify_pen(root / "pen")
    verify_edit(root/"touch_edit")
    verify_collection(root/"calendar", calendar_touch.GESTURES, calendar_touch.verify)
    verify_collection(root/"rows", list(rows_touch.gestures(desktop=True)),
                      lambda stage, state, expected: rows_touch.verify(stage, state, expected, windows=True))
    verify_collection(root/"touch_targets", list(targets_touch.gestures()), targets_touch.verify_windows)
    verify_menu(root/"menu")
    for name, stages, check, data, prefix, events in (
        ("splits", SPLITS, check_split, "ranges.json", ("column ", "row "),
         ["column 231.5", "row 68.5", "column 239.5"]),
        ("switch", SWITCH, check_switch, "toggle.json", ("switch change ",),
         ["switch change " + value for value in ("true", "false", "true", "false", "true", "false", "true")]),
    ):
        folder = root / name
        readings = json.loads((folder/data).read_text())
        assert list(readings) == list(stages), (name, list(readings))
        for stage, nodes in readings.items():
            with Image.open(folder/(stage+".png")) as image:
                check(stage, image, nodes)
        log = (folder/"app.log").read_text().splitlines()
        actual = [line for line in log if line.startswith(prefix)]
        assert actual == events, (name, "callbacks", actual)
        print(name, len(readings), "matched frames and UIA states,", len(events), "callbacks")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, nargs="?", help="contact capture folder or pen folder with --pen")
    parser.add_argument("--pen", action="store_true", help="Check just the pen study in the given directory")
    args = parser.parse_args()
    if args.capture is None:
        args.capture = REPO / "evidence/interaction/touch/windows"
        if args.pen:
            args.capture /= "pen"
        if not args.capture.is_dir():
            parser.error(f"pass a capture folder or restore {args.capture.relative_to(REPO)}")
    if args.pen:
        verify_pen(args.capture)
    else:
        verify(args.capture)
