"""Compare painted rows, headers, selection and scrolling with the SwiftUI replay."""
import argparse
import json
from pathlib import Path

import numpy as np

from fixture import read_rgb

REPO = Path(__file__).resolve().parents[1]
ROOT = REPO / "evidence/interaction/table"
STEPS = [line.split(":")[0] for line in (REPO / "reference/interaction/table.steps").read_text().splitlines()]
EDITS = [line.split(":")[0] for line in (REPO / "ports/table_edits.steps").read_text().splitlines()]
GROUPS = [line.split(":")[0] for line in (REPO / "ports/table_groups.steps").read_text().splitlines()]
COMMANDS = {"command-top", "command-middle", "command-bottom"}
HOLD = {"edge-pending": 318, "edge-bottom": 318, "edge-top": 97,
        "group-edge": 318, "group-pending": 318, "group-preview": 289}
POPUP = COMMANDS | {"context", "keyboard", "first", "reopen", "show", "move-menu", "move-first", "move-command"}
REVEALED = {"open", "nested", "cross-parent", "branch", "sorted", "blocked", *GROUPS}
EXTRA = ["thumb-top", "thumb-bottom", "range", "unextend"]
NAMES = [None, "Albums", "Cascade", "Dawn", "Fields", "Glass", "Harbor", "Moss", "North",
         "Orbit", "Pine", "Rain", "Surf", "Wind", "Blue Hour", "Echo"]
NUMERIC = [10, 5, 13, 12, 7, 3, 11, 8, 6, 2, 9, 4, 1]
SELECTIONS = [0, 1, 1, 14, 15, 1, 1, 2, 2, 2, 2, 2, 2, 2, 14, 14, 8, 9, 10, 11, 12, 13, 13, 12]
OPEN = {"expanded", "child", "sibling", "ancestor", "open-click", "choose"}


def cursor_id(selected, order, *, original=False):
    # Only Blue Hour and Echo descend from Albums in the reference library.
    # Closing Albums moves keyboard focus to the parent, never selection.
    # Scrolling a row out of the viewport leaves it in the display order.
    if not original and selected in (14, 15) and selected not in order:
        return 1
    return selected


def read(folder, steps, file="states.json"):
    states = json.loads((folder / file).read_text())
    assert [s["state"] for s in states] == steps, folder
    return states


def order(name):
    if name in {"manual", "command-top", "menu-up", "edge-pending", "edge-cancel", "edge-bottom", "edge-return"}:
        return [2, 1, *range(3, 14)]
    if name in {"edge-drop", "command-bottom", "command-dismiss", "edge-top"}:
        return [1, *range(3, 14), 2]
    if name in ("drag", "key-down", "outside", "cancel"):
        return [1, 3, 2, *range(4, 14)]
    if name == "open":
        return [1, 14, 15, 3, 2, *range(4, 14)]
    if name in ("nested", "cross-parent"):
        return [1, 15, 14, 3, 2, *range(4, 14)]
    if name == "branch":
        return [3, 2, 1, 15, 14, *range(4, 14)]
    if name in ("numeric", "reverse"):
        return NUMERIC if name == "numeric" else NUMERIC[::-1]
    return [1, 14, 15, *range(2, 14)] if name in OPEN | REVEALED else list(range(1, 14))


def table_rgb(folder, name, scale, *, raw=False):
    # On a Retina Mac the recorder embeds the display profile. The identity
    # markers have known sRGB channels, so compare them in their source space.
    if scale != 2 or (folder.name not in ("gpui", "swiftui") and folder.parent.name != "gpui"):
        return read_rgb(folder, name)
    from io import BytesIO
    from PIL import Image, ImageCms
    with Image.open(folder / (name + ".png")) as image:
        # ScreenCaptureKit can append one point of black padding below
        # the 32 pt title bar and 328 pt window on macOS 27.
        if image.size == (1120, 722) and folder.name != "swiftui":
            assert image.crop((0, 720, 1120, 722)).convert("RGB").getbbox() is None, name
            image = image.crop((0, 0, 1120, 720))
        expected = (1120, 656 if folder.name == "swiftui" else 720)
        assert image.size == expected, (folder, name, image.size)
        rgb = image.convert("RGB")
        if not raw and (profile := image.info.get("icc_profile")):
            source = ImageCms.getOpenProfile(BytesIO(profile))
            rgb = ImageCms.profileToProfile(rgb, source, ImageCms.createProfile("sRGB"))
        return np.asarray(rgb, dtype=np.int16)


def pixels(folder, name, ref, scale, dark, selected, *, wayland=False, web=False, rows=None):
    image = table_rgb(folder, name, scale)
    # The GPUI Mac window includes a title bar. All probes use content coordinates.
    height, width = round(328 * scale), round(560 * scale)
    title = 32 * scale if folder.name == "gpui" else 0
    assert image.shape[1] == width and image.shape[0] == height + title, (folder, image.shape)
    image = image[-height:]
    assert (image[round(77 * scale), round(185 * scale), 0] < 70) == dark, (folder, name, "theme")
    y = round(77 * scale)
    for edge in ref["columns"]:
        # Locate the header divider itself, independently of reported widths.
        x = round(edge * scale)
        rule = image[y-3:y+4, x-3:x+2, 0]
        ink = np.abs(rule - image[y, round(150 * scale), 0]).min(axis=0) >= 12
        if scale == 2 and folder.name in ("gpui", "swiftui"):
            # A one-point rule ends exactly at the reported right edge.
            # Catch a half-point drift even when both dividers are visible.
            assert np.flatnonzero(ink).tolist() == [1, 2], (folder, name, edge, ink)
        else:
            assert ink.any(), (folder, name, edge)

    if len(ref["columns"]) == 2:
        # Removing Genre must remove its old divider as well.
        x = round(413 * scale)
        assert np.abs(image[y-3:y+4, x-3:x+2, 0] - image[y, round(150 * scale), 0]).max() <= 5, name

    if rows is None:
        rows = order(name)
    shown = []
    first = ref["firstCenter"]

    def accent(line):
        return (line[:, 0] < 45) & (line[:, 1] > 55) & (line[:, 2] > 160)

    if name in POPUP - COMMANDS:
        # Keyboard menus open at the center of the row. Secondary clicks
        # open at the pointer. Sample inside the padding of each command.
        keyboard = name in {"keyboard", "first", "reopen", "show"}
        x = 282 if keyboard else 110
        command_y = [round(y * scale) for y in (150, 174)]
        if web:
            # Web reserves 14 pt on both sides. Check the clear margin
            # and the ink 4 pt inside the command, before its label.
            assert not accent(image[command_y, round(x * scale)]).any(), (
                folder, name, "menu gutter")
            x = 298 if keyboard else 118
        active = accent(image[command_y, round(x * scale)])
        assert active.tolist() == [name in {"first", "show", "move-first"}, name == "move-command"], (
            folder, name, "menu highlight")

    blue = accent(image[:, round(500 * scale)])
    expected_blue = np.zeros(height, dtype=bool)
    for index, row in enumerate(rows):
        center = first + index * ref["pitch"]
        start, end = max(92, center - 12), min(328, center + 12)
        if end <= start:
            continue
        shown.append(row)
        if row in selected:
            expected_blue[round(start * scale):round(end * scale)] = True
        # Each custom cell encodes its row ID in the blue channel. Verify its
        # vertical edges, including partially clipped cells, and the child indent.
        x = round((44 if row in (14, 15) else 31) * scale)
        a, b = round(start * scale), round(end * scale)
        ink = image[a:b, x]
        marker = np.flatnonzero(np.abs(ink - [242, 46, row * 16]).max(axis=1) <= 5) + a
        bounds = [round(max(92, center-6) * scale), round(min(328, center+6) * scale)]
        assert len(marker) and max(abs(marker[0]-bounds[0]), abs(marker[-1]+1-bounds[1])) <= 2, (
            folder, name, row, "marker", marker, bounds)
    if name in HOLD:
        # A held drag scrolls the selected row out of view. Only the two-point
        # insertion line should be blue, from the leading to the trailing inset.
        y = HOLD[name]
        a, b = round((y-1)*scale), round((y+1)*scale)
        expected_blue[a:b] = True
        # Subpixel type can have blue fringes at fractional scale. Measure
        # the actual insertion color across the entire row, including both ends.
        stripe = image[a-1:b+1]
        ink = np.abs(stripe - [0, 122, 255]).max(axis=2) <= 12
        left, right = round(10*scale), round(533*scale)
        span = np.arange(width)
        inside = (span > left) & (span < right-1)
        if wayland and name in {"edge-top", "group-preview"}:
            # Sway composites the pointer over the insertion line.
            inside &= (span < 98*scale) | (span >= 109*scale)
        lines = np.flatnonzero(ink[:, inside].all(axis=1))
        assert len(lines) and abs(len(lines)-(b-a)) <= 1 and lines[0] <= 2 and lines[-1] >= b-a-1, (
            folder, name, "insertion line", lines)
        assert not ink[lines, :left-1].any() and not ink[lines, right+1:].any(), (folder, name, "insets")
    assert (blue[round(92*scale):] != expected_blue[round(92*scale):]).sum() <= 4, (folder, name, "highlight")
    # The center of the Web indicator shifts from 554 to 551.5 pt as it
    # widens on hover. Measure the cap over that band, away from the edge.
    knob = image[:, round(551 * scale):round((554 if web else 551) * scale) + 1, 0]
    thumb = np.flatnonzero(((knob > 80) & (knob < 180)).any(axis=1) & (np.arange(height) >= 92*scale))
    assert len(thumb), (folder, name, "scrollbar")
    return shown, [round(int(thumb[0])/scale, 2), round((int(thumb[-1])+1)/scale, 2)]


def accessibility(row, shown, selected, widths, scale, windows, web=False):
    name = row["state"]
    labels = [NAMES[i] for i in shown]
    headers = ["Title", "Genre", "Tracks"]
    if len(widths) == 2:
        headers.remove("Genre")
    if row["column"] != "manual":
        headers[-1 if row["column"] == "tracks" else 0] += ", descending" if row["descending"] else ", ascending"
    if name in EDITS:
        expected = ["Show Genre" if len(widths) == 2 else "Hide Genre", "Move to top"]
        if name in COMMANDS:
            expected += ["Move up", "Move down"]
            assert row["enabled"] == [True, name != "command-top", name != "command-top", name != "command-bottom"], (
                name, "available commands", row["enabled"])
        assert row["menu"] == (expected if name in POPUP else []), (name, row["menu"])
    if web:
        # DOM semantics and actual mounted controls. OS accessibility APIs
        # are exercised separately by the native replays.
        assert row["grid"] == ["Releases", len(row["ids"]) + 1, len(headers)], name
        assert row["headers"] == headers, (name, row["headers"])
        def row_name(i):
            suffix = ", expanded" if name in OPEN | REVEALED else ", collapsed"
            return NAMES[i] + suffix if i == 1 else NAMES[i]

        assert row["cells"] == [[row_name(i), NAMES[i], len(headers), row["ids"].index(i) + 2,
                                 2 if i in (14, 15) else 1, i in selected,
                                 str(name in OPEN | REVEALED).lower() if i == 1 else None]
                                for i in shown], (name, row["cells"])
        button = "Collapse Albums" if name in OPEN | REVEALED else "Expand Albums"
        assert row["buttons"] == ([button] if 1 in shown else []), name
        # The cursor keeps the hidden child, while the accessibility focus
        # follows keyboard navigation to its visible, collapsed parent.
        active = row["selection"]
        if active in (14, 15) and name not in OPEN | REVEALED:
            active = 1
        target = row_name(active) if active in shown else None
        assert row["active"] == target, (name, row["active"], target)
        focus = "menu" if name in POPUP else "treegrid" if name != "initial" else None
        assert row["focus"] == focus, (name, row["focus"])
    else:
        nodes = row["nodes"]
    if windows and name in POPUP and "role" not in row:
        assert not nodes, name
        return
    if windows:
        assert row["role"] == 50028 and row["focused"] == (name != "initial" and name not in POPUP), name
        assert [n["label"] for n in nodes] == headers + labels, (name, nodes)
        assert [n["width"] for n in nodes[:len(widths)]] == widths, name
    elif not web:
        def names(role):
            return [n["label"] for n in nodes if n["role"] == role]

        assert names("tree table") == ["Releases"] and names("column header") == headers, name
        assert names("table row") == labels and names("table cell")[::len(widths)] == labels, name
        assert [n["label"] for n in nodes if n["selected"]] == [NAMES[i] for i in shown if i in selected], name
        button = "Collapse Albums" if name in OPEN | REVEALED else "Expand Albums"
        assert names("button") == ([button] if 1 in shown else []), name
        target = NAMES[row["selection"]] if row["selection"] in shown else "Releases"
        assert row["focus"] == ([] if name == "initial" or name in POPUP else [target]), (name, row["focus"])
    if name in ("next", "numeric", "reverse", "restored"):
        label, top = row["retained"]
        assert label == "Cascade" and abs(top - (33 + 24 * shown.index(2)) * scale) <= 1, (name, top)


def verify_edits(folder, reference, backend, scale, dark):
    """The host controls manual order. Its requests must survive cancellation,
    command dispatch, display projection and platform accessibility updates."""
    frames = {}
    native_scale = scale if backend == "mac" else 1
    native_edits = ["selected", "hidden", "shown", "manual", "drag", "key-up", "key-down",
                    "open", "nested", "branch", "sorted"]
    native = {r["state"]: r for r in read(reference, native_edits, "edits.json")}
    move_states = ["menu-down", "menu-up", "edge-drop", "edge-return"]
    for frame in read(reference, move_states, "moves.json"):
        expected = ["Move down"] if frame["state"] == "menu-down" else ["Move down", "Move up"]
        assert frame["commands"] == expected, (reference, frame)
        native[frame["state"]] = frame
    commits = {"menu-down", "menu-up", "edge-drop", "edge-return", "drag", "key-up", "key-down", "nested", "branch"}
    moves = 0
    layout = native["selected"]
    for row in read(folder, EDITS, "edits.json"):
        name = row["state"]
        selection = {"home": 1, "context": 1, "dismiss": 1, "nested": 14, "cross-parent": 14,
                     "branch": 1, "sorted": 1}.get(name, 2)
        if name in native:
            layout = native[name]
            assert layout["selection"] == selection and layout["rows"] == len(order(name)), name
            assert layout["active"] and layout["scale"] == native_scale and ("Dark" in layout["appearance"]) == dark
        if name in HOLD:
            layout = native["edge-return" if name == "edge-top" else "edge-drop"]
        elif name == "edge-cancel":
            layout = native["manual"]
        moves += name in commits
        assert row["moves"] == moves, (folder, name, "move dispatch", row["moves"], moves)
        widths = np.diff([10, *layout["columns"]]).tolist()
        sort = "manual" if EDITS.index("manual") <= EDITS.index(name) <= EDITS.index("branch") else "title"
        assert row["selection"] == selection and row["ids"] == order(name), (folder, name, "identity")
        assert row["column"] == sort and not row["descending"], (name, "sort")
        assert np.allclose(row["widths"], widths, atol=.01, rtol=0), (name, row["widths"])
        shown, thumb = pixels(folder, name, layout, scale, dark, [] if name in POPUP else [selection],
                              wayland=backend == "wayland", web=backend == "web")
        if name in native:
            reference_rows, reference_thumb = pixels(reference, name, layout, native_scale, dark, [selection])
            assert reference_rows == shown and np.max(np.abs(np.subtract(thumb, reference_thumb))) <= 2, name
        if backend != "mac":
            accessibility(row, shown, [selection], widths, scale, backend == "windows", backend == "web")
        frames[name] = dict(selection=selection, visible=shown, widths=widths, sort=sort,
                            moves=moves, insertion=HOLD.get(name), thumb=thumb)
    if backend == "web":
        def option(value):
            return "None" if value is None else f"Some({value})"

        commands = [f"move {m['row']} {option(m['parent'])} {option(m['before'])}"
                    for m in json.loads((folder / "moves.json").read_text())]
    else:
        commands = [line for line in (folder / "app.log").read_text().splitlines() if line.startswith("move ")]
    assert commands == [
        "move 2 None Some(3)",  # menu down
        "move 2 None Some(1)",  # menu up
        "move 2 None None",  # held to bottom
        "move 2 None Some(1)",  # held to top
        "move 2 None Some(4)",  # drag below Dawn
        "move 2 None Some(3)",  # Alt-Up
        "move 2 None Some(4)",  # Alt-Down
        "move 14 Some(1) None",  # append below Echo inside Albums
        "move 1 None Some(4)",  # move Albums with its children
    ], (folder, "move callbacks", commands)
    return frames


def verify_column_layout(folder, scale=1):
    """Measure the cell marker and focus ring independently of the data log."""
    def image(name):
        return table_rgb(folder, name, scale)[-round(328 * scale):]

    for name, x in [("cascade", 31), ("preview", 31), ("cancel", 31), ("outside", 31),
                    ("last", 312), ("header", 312), ("middle", 203), ("first", 312),
                    ("reset", 312), ("width-cancel", 312), ("width-commit", 333.5),
                    ("width-escape", 333.5), ("width-apply", 400), ("width-back", 400)]:
        marker = image(name)[round(133 * scale), round(x * scale)]
        assert np.max(np.abs(marker - [242, 46, 32])) <= 5, (folder, name, marker)
    for name, edge in [("preview", 533), ("cancel", 533), ("last", 533),
                       ("header", 291), ("middle", 182), ("first", 10)]:
        x = round(edge * scale)
        area = image(name)[round(71 * scale):round(81 * scale), x-3:x+4]
        blue = (area[:, :, 0] < 55) & (area[:, :, 1] > 65) & (area[:, :, 2] > 190)
        assert bool(blue.all(axis=0).any()) == (name not in ("cancel", "last")), (folder, name)


def verify_native_columns(folder):
    initial, moved = json.loads((folder / "columns.json").read_text())
    assert initial["slots"] == [0, 1, 2] and moved["slots"] == [1, 2, 0], (folder, moved)
    assert initial["selection"] == moved["selection"], (folder, moved)
    assert np.allclose(moved["widths"], [initial["widths"][i] for i in moved["slots"]], atol=1), moved


def verify_position_reveal(folder, scale=1):
    """A focused Dawn alone is insufficient when both moved releases fit."""
    for name in ("end", "escape", "back"):
        image = table_rgb(folder / "positions", name, scale)[-328 * scale:]
        # Read the uninterrupted selection at the trailing edge, independently
        # of the callback, then locate the two colored row identifiers in it.
        red, green, blue = image[92 * scale:, 500 * scale].T
        selected = np.flatnonzero((red < 45) & (green > 55) & (blue > 160)) + 92 * scale
        assert len(selected) == 48 * scale and selected[-1] - selected[0] == 48 * scale - 1, (folder, name, selected)
        for i, row in enumerate((2, 3)):
            marker = image[selected[0] + (i * 24 + 12) * scale, 31 * scale]
            assert np.max(np.abs(marker - [242, 46, row * 16])) <= 5, (folder, name, row, marker)


def verify_groups(folder, reference, backend, scale, dark):
    """Check cursor and membership separately. The release after a keyboard
    interruption must not submit the old drag or collapse the new selection."""
    commits = ["group-drag", "group-up", "group-down", "group-top", "group-append"]
    commands = [line for line in (folder / "app.log").read_text().splitlines() if line.startswith("move_rows ")]
    assert commands == [f"move_rows [2, 3] None {anchor}" for anchor in
                        ("Some(5)", "Some(4)", "Some(5)", "Some(1)", "None")], (folder, commands)
    swift = {}
    if backend in ("mac", "windows") or (reference / "groups.json").is_file():
        swift = {r["state"]: r for r in read(reference, ["group-pair", *commits], "groups.json")}
    if backend in ("x11", "wayland") and not (folder / "edits.json").exists():
        # The focused replay skips the column resizing and visibility edits.
        layout = read(reference, STEPS)[0]
    else:
        layout = next(r for r in json.loads((reference / "edits.json").read_text()) if r["state"] == "open")
    widths = np.diff([10, *layout["columns"]]).tolist()
    branch = [1, 15, 14]
    first = [2, 3, *branch, *range(4, 14)]
    after = [*branch, 4, 2, 3, *range(5, 14)]
    orders = {"group-manual": first, "group-drag": after, "group-up": [*branch, *range(2, 14)],
              "group-down": after, "group-top": first, "group-append": [*branch, *range(4, 14), 2, 3]}
    selections = {"group-sorted": (15, [2, 15]), "group-click": (2, [2]), "group-pair": (3, [2, 3]),
                  "group-key": (2, [2]), "group-restore": (3, [2, 3]), "group-home": (1, [1]),
                  "group-child": (15, [1, 15]), "group-single": (15, [15])}
    ids = order("blocked")
    results = {}
    moves = 0
    for row in read(folder, GROUPS, "groups.json"):
        name = row["state"]
        ids = orders.get(name, ids)
        if name in selections:
            cursor, members = selections[name]
        moves += name in commits
        assert (row["selection"], row["members"], row["moves"]) == (cursor, members, moves), (folder, name, row)
        assert row["ids"] == ids and np.allclose(row["widths"], widths, atol=.01, rtol=0), (name, row["ids"])
        assert row["column"] == ("title" if name in GROUPS[:3] else "manual"), name
        if name in swift:
            assert swift[name]["ids"] == [i for i in ids if i not in (14, 15)], (name, swift[name])
            assert swift[name]["members"] == swift[name]["selected"] == members, (name, swift[name])
        popup = name in ("group-context", "group-menu", "group-options")
        if backend != "mac":
            items = ["Hide Genre", "Move to top"] if name == "group-context" else [
                "Hide Genre", "Move selection to top", "Move selection to bottom",
                "Move selection up", "Move selection down"]
            assert row["menu"] == (items if popup else []), (name, row["menu"])
        result = dict(ids=ids, cursor=cursor, selection=members, moves=moves)
        if not popup:
            # Bottom scroll limit includes the two expanded children.
            at_end = name in {"group-edge", "group-pending", "group-append"}
            ref = dict(layout, firstCenter=328 - 10 - (len(ids) - .5)*layout["pitch"]) if at_end else layout
            shown, thumb = pixels(folder, name, ref, scale, dark, members, rows=ids,
                                  wayland=backend == "wayland", web=backend == "web")
            if backend != "mac":
                accessibility(row, shown, members, widths, scale, backend == "windows")
            result.update(visible=shown, thumb=thumb, insertion=HOLD.get(name))
        results[name] = result
    return results


def check_drop_frames(folder, conditions, scale=1):
    # Older Mac archives predate the second sample. A partial new set
    # must never be accepted as a complete comparison.
    if not any(name.endswith("-idle.png") for name in conditions):
        return
    names = ("edge-drop", "edge-return", "drag", "nested", "branch")
    pairs = [(name, name + "-idle") for name in names]
    layers = ("edge-drop-body", "edge-drop-tracks")
    if any(name + ".png" in conditions for name in layers):
        pairs.extend(("edge-drop", name) for name in layers)
    for name, sample in pairs:
        assert conditions[sample + ".png"] == conditions[name + ".png"], (folder, name, "window changed")
        # Ignore the title bar and toolbar. Compare all rows, including
        # clipping, the drop indicator and the scroll thumb.
        early = table_rgb(folder, name, scale, raw=True)[-round(236 * scale):]
        late = table_rgb(folder, sample, scale, raw=True)[-round(236 * scale):]
        if early.shape != late.shape:
            raise AssertionError((folder, name, "row image resized", early.shape, late.shape))
        if not np.array_equal(early, late):
            # Web replays use temporary folders. Keep enough information in
            # the failure log to distinguish a stale row from a moving thumb.
            delta = np.abs(early - late)
            y, x = np.nonzero(delta.any(axis=2))
            raise AssertionError((folder, name, sample, "row pixels changed after drop", {
                "pixels": len(x), "max_channel_delta": int(delta.max()),
                "body_xywh": [int(x.min()), int(y.min()), int(np.ptp(x)) + 1, int(np.ptp(y)) + 1],
            }))


def verify(folder, reference, backend, dark=False, scale=1):
    native = read(reference, STEPS)
    native_scale = scale if backend == "mac" else 1
    assert [s["selection"] for s in native] == SELECTIONS, reference
    steps = STEPS + EXTRA if backend in ("x11", "wayland", "web") else STEPS
    actual = read(folder, steps)
    if backend == "mac":
        conditions = json.loads((folder / "conditions.json").read_text())
        check_drop_frames(folder, conditions, scale)
        for name in steps + EDITS:
            sample = conditions[name + ".png"]
            assert sample["applicationActive"] and sample["mainWindow"] and sample["keyWindow"], name
            assert sample["scale"] == scale and ("Dark" in sample["appearance"]) == dark, name
    if backend == "windows":
        windows = json.loads((folder / "observations.json").read_text())["states"]
        groups = GROUPS if (folder / "groups.json").is_file() else []
        assert [r["state"] for r in windows] == steps + EDITS + groups and len({r["window"] for r in windows}) == 1
        assert all(r["title"] == "Glass table" and r["dpi"] == 96 and r["windows"] == 1 and
                   r["size"] == [560, 328] for r in windows)
    frames = {}
    for index, row in enumerate(actual):
        name = row["state"]
        ref = native[min(index, len(native)-1)]
        assert ref["active"] and ref["outline"] and ref["pitch"] == 24 and ref["scale"] == native_scale
        assert ("Dark" in ref["appearance"]) == dark and ref["rows"] == len(order(name))
        expected = 11 if name == "range" else ref["selection"]
        assert row["selection"] == expected and row["ids"] == order(name), (folder, name, "identity")
        assert row["column"] == ref["column"] and row["descending"] == ref["descending"], (name, "sort")
        widths = np.diff([10, *ref["columns"]]).tolist()
        assert np.allclose(row["widths"], widths, atol=.01, rtol=0), (name, row["widths"], widths)
        geometry = dict(ref, firstCenter=109) if name == "thumb-top" else ref
        selected = [11, 12] if name == "range" else [expected]
        shown, thumb = pixels(folder, name, geometry, scale, dark, selected, web=backend == "web")
        if name in STEPS:
            swift_rows, swift_thumb = pixels(reference, name, ref, native_scale, dark, selected)
            assert swift_rows == shown and np.max(np.abs(np.subtract(thumb, swift_thumb))) <= 2, (name, thumb, swift_thumb)
        else:
            assert thumb == frames["reset" if name == "thumb-top" else "back"]["thumb"], name
        if backend != "mac":
            accessibility(row, shown, selected, widths, scale, backend == "windows", backend == "web")
        frames[name] = dict(selection=expected, visible=shown, highlighted=[i for i in shown if i in selected],
                            widths=widths, thumb=thumb)
    edits = verify_edits(folder, reference, backend, scale, dark)
    return dict(backend=backend, scale=scale, edits=edits, appearance="dark" if dark else "light",
                swiftui_states=len(native), observations=len(actual), frames=frames)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--check-recorded", action="store_true")
    source.add_argument("--web", nargs=3, metavar=("FOLDER", "THEME", "SCALE"))
    for platform in ("mac", "windows", "x11", "wayland"):
        source.add_argument("--" + platform, type=Path)
    parser.add_argument("--retina", action="store_true", help="Compare a 2× SwiftUI reference and Mac capture")
    parser.add_argument("--groups-only", action="store_true", help="Check only the Linux group replay")
    parser.add_argument("--reference", type=Path, help="Override the SwiftUI capture root")
    args = parser.parse_args()
    if args.retina and not args.mac:
        parser.error("--retina requires --mac")
    reference = args.reference or args.mac or ROOT / "mac"
    if args.web:
        path, theme, factor = args.web
        folder, scale = Path(path), int(factor)
        assert theme in ("light", "dark") and scale in (1, 2)
        result = verify(folder, reference / theme / "swiftui", "web", theme == "dark", scale)
        conditions = json.loads((folder / "conditions.json").read_text())
        assert any(name.endswith("-idle.png") for name in conditions)
        check_drop_frames(folder, conditions, scale)
        frames, edits = result["frames"], result["edits"]
        print(json.dumps(dict(steps=len(frames), edits=len(edits), callbacks=edits["blocked"]["moves"],
                              thumb=[frames[name]["thumb"] for name in ("initial", "child", "last")],
                              columns=[x["widths"] for x in (frames["wider"], edits["hidden"], edits["shown"])],
                              range=frames["range"]["highlighted"], branch=edits["branch"]["visible"],
                              insertions=[edits[name]["insertion"] for name in EDITS if name in HOLD])))
        raise SystemExit
    for platform in ("mac", "windows", "x11", "wayland"):
        path = getattr(args, platform)
        if not path and not args.check_recorded:
            continue
        path = path or ROOT / platform
        for theme in ("light",) if platform == "x11" else ("light", "dark"):
            theme_dir = path if platform == "x11" else path / theme
            scales = {"mac": [2 if args.retina else 1], "x11": [1, 1.25, 1.5, 2], "wayland": [1, 2]}.get(platform, [1])
            for scale in scales:
                folder = theme_dir / str(scale) if len(scales) > 1 else theme_dir
                if platform == "mac":
                    folder /= "gpui"
                if not args.check_recorded:
                    if platform in ("mac", "windows"):
                        verify_position_reveal(folder, scale)
                        verify_native_columns(reference / theme / "swiftui")
                        verify_column_layout(folder / "columns", scale)
                    groups = verify_groups(folder, reference / theme / "swiftui", platform, scale, theme == "dark")
                    (folder / "group-results.json").write_text(json.dumps(groups, indent=2) + "\n")
                    print(platform, theme, scale, len(groups), "group states")
                if args.groups_only and platform in ("wayland", "x11") and not args.check_recorded:
                    continue
                result = verify(folder, reference / theme / "swiftui", platform, theme == "dark", scale)
                file = folder / "results.json"
                if args.check_recorded:
                    assert json.loads(file.read_text()) == result, file
                else:
                    file.write_text(json.dumps(result, indent=2) + "\n")
                print(platform, theme, scale, result["observations"], "table states and", len(result["edits"]), "edits")
