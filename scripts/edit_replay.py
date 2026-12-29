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
