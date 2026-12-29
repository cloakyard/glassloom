"""Shared keyboard and selection cases for the desktop editing examples."""

# Title, client size, click target and Edit bounds in the fixed example scenes.
# Library filters with GlassTextField. The search example uses GlassSearch.
SCENES = {
    "library": ("Place Library", (680, 400), (60, 72), (9, 61, 181, 83)),
    "search": ("Glass search", (600, 448), (480, 26), (312, 8, 592, 44)),
    "touch_edit": ("Trail notes", (396, 320), (210, 84), (21, 73, 375, 95)),
}
TRAIL = "Cafe\u0301 trail"
ROUTE = "North shore\nVisible at dawn\nReturn by noon"
PROTECTED = ("masked", "protected-copy", "protected-cut")
MIXED = "A\r\nB\tC\rD"


def focus_at(app, stage):
    if app != "touch_edit":
        return "Find places"
    if stage in PROTECTED:
        return "Gate code"
    if stage.endswith("-lines") or stage.startswith("document-"):
        return "Route"
    return "Trail name"


def sequence(app):
    # Stage, key chord, expected plain text, whole selection. Undoing a cut
    # restores the selection. Redoing a paste leaves the insertion point at end.
    yield "focused", "", TRAIL if app == "touch_edit" else "", False
    if app == "touch_edit":
        yield "accent-selected", "Ctrl+A", TRAIL, True
    yield "typed", "P", "p", False
    yield "selected", "Ctrl+A", "p", True
    yield "empty-paste", "Ctrl+V", "p", True
    yield "copied", "Ctrl+C", "p", True
    yield "cut", "Ctrl+X", "", False
    yield "undo", "Ctrl+Z", "p", True
    yield "redo-y", "Ctrl+Y", "", False
    yield "undo-again", "Ctrl+Z", "p", True
    yield "redo-shift-z", "Ctrl+Shift+Z", "", False
    yield "pasted", "Ctrl+V", "p", False
    yield "undo-paste", "Ctrl+Z", "", False
    yield "redo-paste", "Ctrl+Y", "p", False
    if app == "touch_edit":
        yield "all-lines", "Ctrl+A", ROUTE, True
        yield "replace-lines", "Ctrl+V", "p", False
        yield "undo-lines", "Ctrl+Z", ROUTE, True
        yield "redo-lines", "Ctrl+Shift+Z", "p", False
        # Keep reading Route while focus moves to Gate code. A masked field
        # must never expose its document or its selection through UIA.
        yield "masked", "Ctrl+A", "p", False
        yield "protected-copy", "Ctrl+C", "p", False
        yield "protected-cut", "Ctrl+X", "p", False
        yield "field-mixed", "Ctrl+V", "A  B C D", False
        yield "field-restored", "Ctrl+Z", "p", True
        yield "document-mixed", "Ctrl+V", "A\nB\tC\nD", False
        yield "document-restored", "Ctrl+Z", "p", True


def check_trail_selections(lines):
    """Check every change reported by Trail Notes during render, in UTF-16 units."""
    events = []
    for line in lines:
        if line.startswith("selection "):
            _, field, start, end = line.split()
            events.append((field, int(start), int(end)))
    owners = {"Trail name": "title", "Route": "route", "Gate code": "code"}
    clicks = {"all-lines": len(ROUTE.splitlines()[0]), "masked": 5, "field-mixed": 1, "document-mixed": 1}
    previous = None
    i = 0
    for stage, _, value, selected in sequence("touch_edit"):
        field = owners[focus_at("touch_edit", stage)]
        end = len(value.encode("utf-16-le")) // 2
        # The protected fixture logs offsets only. UIA reads Route at these steps.
        expected = ("code", 0, 5) if stage in PROTECTED else (field, 0 if selected else end, end)
        if expected == previous:
            continue
        # A click can paint before Ctrl+A, and Ctrl+A before a mixed Paste.
        # Both preparation steps can coalesce with the next update.
        if stage in clicks:
            click = clicks[stage]
            if i < len(events) and events[i] == (field, click, click):
                i += 1
            if stage.endswith("-mixed") and i < len(events) and events[i] == (field, 0, 1):
                i += 1
        assert i < len(events) and events[i] == expected, (stage, i, expected, events[i:i+1])
        i += 1
        previous = expected
    assert i == len(events), ("unexpected trailing selection changes", len(events) - i)
    return events


def check_atspi_focus(app, stage, row):
    assert row["focus"] == focus_at(app, stage), (stage, "focus")
    assert row["role"] == ("password text" if stage in PROTECTED else "entry"), (stage, "role")
    if stage in PROTECTED:
        # Never include an unexpected password value in a diagnostic.
        allowed = {"focus", "role", "textInterface", "children", "range", "systemClipboardIsP"}
        assert row.keys() <= allowed, (stage, "unexpected protected data")
        assert row["textInterface"] is False and row["children"] == 0, stage
        assert row["range"] == "selection code 0 5", stage


def check_uia_carets(rows, crops):
    """Validate nonempty, focused insertion ranges against selected text and painted lines."""
    import numpy as np

    for stage, row in rows.items():
        if stage in PROTECTED or not row["value"] or row["selected"]:
            continue
        boxes = row["rectangles"]
        assert len(boxes) == 1, (stage, "caret count")
        box = boxes[0]
        x, y, w, h = (box[key] for key in ("x", "y", "w", "h"))
        height, width = crops[stage].shape[:2]
        assert w == 0 and 0 <= x < width and 0 <= y < y+h <= height, (stage, box)
        # Each reference selection has already been checked against the painted fill.
        ref = "selected"
        if stage == "focused":
            ref = "accent-selected"
        elif row["field"] == "Route":
            ref = "all-lines" if stage == "document-mixed" else "document-restored"
        line = rows[ref]["rectangles"][-1]
        assert abs(y-line["y"]) <= 1 and abs(h-line["h"]) <= 1, (stage, "caret line", box)
        if stage.endswith("-mixed"):
            # Both mixed fixtures end in D. Compare the last changed column
            # on that line with the caret, including a possible blink stroke.
            band = slice(round(y), round(y+h))
            previous = "typed" if stage == "field-mixed" else "redo-lines"
            change = abs(crops[stage][band] - crops[previous][band]).max(axis=(0, 2))
            ink = np.flatnonzero(change > 18)
            assert ink.size and abs(x-ink[-1]) <= 3, (stage, "caret at last glyph", box)
        else:
            assert abs(x-line["x"]-line["w"]) <= 1, (stage, "caret at selection end", box)


def check_restored_paint(app, crops):
    import numpy as np

    def changed_columns(first, second, rows=slice(None)):
        delta = abs(crops[second][rows] - crops[first][rows])
        return (delta.max(axis=(0, 2)) > 18).sum()

    # Typing and pasting must paint the same text. Compare the restored
    # editor as well as the selection so a stale blank frame cannot pass.
    # Allow up to two columns for the blinking caret at a subpixel boundary.
    assert (np.max(abs(crops["typed"] - crops["cut"]), axis=2) > 18).sum() > 24, app
    repeats = [
        ("typed", "pasted", "redo-paste"),
        ("cut", "redo-y", "redo-shift-z", "undo-paste"),
        ("selected", "empty-paste", "copied", "undo", "undo-again"),
    ]
    if app == "touch_edit":
        repeats.extend([("all-lines", "undo-lines"), ("replace-lines", "redo-lines"),
                        ("selected", "field-restored")])
    for first, *others in repeats:
        for stage in others:
            assert changed_columns(first, stage) <= 2, (app, first, stage)
    if app == "touch_edit":
        assert all(np.array_equal(crops["masked"], crops[stage]) for stage in PROTECTED)
        # The mixed paste replaces "p" with a longer single line in the field
        # and three lines in Route. Exclude two possible caret positions.
        for stage in ("focused", "typed", "cut"):
            assert changed_columns(stage, "field-mixed") > 4, (stage, "field-mixed")

        # Derive line bands and widths from the selected Route on this host.
        # One or two letters per line must change real ink, but occupy less
        # than half the old sentence. Undo returns to a selected first line.
        fill = np.max(abs(crops["all-lines"] - (186, 214, 251)), axis=2) <= 2
        rows = np.flatnonzero(fill.any(axis=1))
        for index, band in enumerate(np.array_split(rows, len(ROUTE.splitlines()))):
            assert band.size, ("all-lines", index)
            width = fill[band].any(axis=0).sum()
            changed = changed_columns("redo-lines", "document-mixed", band)
            assert 4 < changed < width / 2, ("document-mixed", index, changed, width)
            if index:
                assert changed_columns("redo-lines", "document-restored", band) <= 2, ("document-restored", index)
