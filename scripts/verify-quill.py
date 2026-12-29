#!/usr/bin/env python3
"""Compare Quill text, selections, rendered styles and field glass against an independent replay."""
from functools import partial

import numpy as np

from studio_capture import ROOT, changes_at, read_rows, rgb, run, step_list
from studio_editor import NOTE, compare_swiftui

ARCHIVE = ROOT / "evidence/interaction/quill"
STEPS = step_list("quill")
until = partial(changes_at, STEPS)


def expected(step):
    def insert(value):
        return NOTE[:10] + "\n" + value + NOTE[10:]

    gold = NOTE.replace("Blue", "Gold")
    return until(step, ("start", NOTE), ("newline", insert("")), ("typex", insert("x")),
                 ("typexy", insert("xy")), ("undotype", insert("")), ("redotype", insert("xy")),
                 ("cut", NOTE[10:]), ("uncut", insert("xy")), ("recut", NOTE[10:]),
                 ("paste", insert("xy")), ("restore", NOTE), ("replace", gold),
                 ("unreplace", NOTE), ("rereplace", gold), ("reset", NOTE),
                 ("removeemoji", NOTE.replace("🌊", "")), ("undoemoji", NOTE))


def check_edits(folder):
    records = [line.split("\t") for line in (folder / "edits.tsv").read_text(encoding="utf-8").splitlines()]
    return check_records(records)


def check_records(records, *, mounted=False):
    # Hidden Metal does not receive wheel deltas. Keep the complete wheel
    # sequence and original wrap expectations for the foreground fixtures.
    steps = [s for s in STEPS if not mounted or s not in ("wheel", "backwheel")]
    assert [r[0] for r in records] == steps
    selections = {}
    for step, a, b, undo, redo, align, spans, data in records:
        assert bytes.fromhex(data).decode() == expected(step), (step, "text")
        selections[step] = int(a), int(b)
        assert align == (step if step in ("center", "right") else "left"), step
        styles = until(step, ("start", ""), ("bold", "0-10:100,"), ("uniform", "0-19:100,"),
                       ("undoformat", "0-10:100,"), ("redoformat", "0-19:100,"),
                       ("italic", "0-19:110,"), ("underline", "0-19:111,"), ("plain", ""))
        assert spans == styles, (step, spans)
        history = until(step, ("start", "00"), ("bold", "10"), ("undoformat", "11"),
                        ("redoformat", "10"), ("restart", "00"), ("newline", "10"),
                        ("undotype", "11"), ("redotype", "10"), ("uncut", "11"),
                        ("recut", "10"), ("restore", "00"), ("replace", "10"),
                        ("unreplace", "01"), ("rereplace", "10"), ("reset", "00"),
                        ("removeemoji", "10"), ("undoemoji", "01"), ("finish", "00"))
        assert undo + redo == history, (step, undo, redo)

    # Font advances can change the end of a visual row and the page-up column.
    wrap = selections["wrapend"][0]
    page = selections["page"][0]
    assert 61 < wrap < 230 and 0 < page < 253, (wrap, page)
    # The second visual line may end at a word break on a wider font.
    end = selections["wrapselect"][1] if mounted else 230
    assert wrap < end <= 230 and (end == 230 or NOTE[end - 2].isspace()), (wrap, end)
    for step, actual in selections.items():
        target = until(step, ("start", 0), ("title", (0, 10)), ("mixed", (0, 19)),
                       ("restart", 0), ("lineend", 10), ("newline", 11), ("typex", 12),
                       ("typexy", 13), ("undotype", 11), ("redotype", 13), ("top", 0),
                       ("across", (0, 11)), ("two", (0, 13)), ("cut", 0), ("uncut", (0, 13)),
                       ("recut", 0), ("paste", 13), ("restore", 0), ("first", (11, 15)),
                       ("second", (28, 32)), ("third", (253, 257)), ("wrapped", (11, 15)),
                       ("previous", (253, 257)), ("replace", 257), ("unreplace", (11, 257)),
                       ("rereplace", 257), ("last", 303), ("lastline", (295, 303)), ("page", page),
                       ("begin", 0), ("drag", (0, 26)), ("unicode", 46), ("emoji", 60),
                       ("grapheme", (58, 60)), ("removeemoji", 58), ("undoemoji", (58, 60)),
                       ("paragraph", 61), ("wrapend", wrap), ("wrapselect", (wrap, end)), ("finish", 0))
        if isinstance(target, int):
            target = (target, target)
        assert actual == target, (step, actual, target)
    return {k: list(v) for k,v in selections.items()}


def check_tree(row, step, selection):
    assert not row["assisted"]
    entries = {n["name"]: n for n in row["controls"] if n["role"] == "entry"}
    value = expected(step)
    assert {k: n["value"] for k,n in entries.items()} == {
        "Notes": value, "Find": "z" if step == "nomatch" else "Blue", "Replace with": "Gold"
    }, step
    # AT-SPI counts Unicode scalars. GPUI reports UTF-16, including a surrogate pair.
    offsets = [len(value.encode("utf-16-le")[:2*i].decode("utf-16-le")) for i in selection]
    assert entries["Notes"].get("selection") == (offsets if offsets[0] != offsets[1] else None), step
    focus = until(step, ("start", "Notes"), ("find", "Find"), ("replacebox", "Replace with"),
                  ("backfield", "Find"), ("finish", "Notes"))
    assert [n["name"] for n in row["controls"] if n["focused"]] == [focus], step
    if step in ("replacebox", "backfield", "frost"):
        assert entries[focus]["selection"] == [0, 4], step
    controls = {n["name"]: n for n in row["controls"] if n["role"] == "toggle button"}
    if step in ("title", "bold", "mixed", "uniform", "italic", "underline", "plain"):
        assert controls["Bold"]["checked"] == (step in ("bold", "uniform", "italic", "underline")), step
        assert controls["Italic"]["checked"] == (step in ("italic", "underline")), step
        assert controls["Underline"]["checked"] == (step == "underline"), step
    return focus


def replay(folder, host, scale):
    mac = host == "mac"
    print(host, scale, flush=True)
    rows, conditions = read_rows(folder, host, STEPS)
    selections = check_edits(folder)
    frames, focus = {}, {}
    for row in rows:
        step = row["state"]
        assert row["title"] == "Quill" and row["windows"] == 1, row["title"]
        if mac:
            info = conditions[step + ".png"]
            assert info["applicationActive"] and info["keyWindow"] and info["scale"] == scale
        elif host == "windows":
            assert row["dpi"] == 96 and row["size"] == [640, 488]
        else:
            focus[step] = check_tree(row, step, selections[step])
        frame = rgb(folder/(step+".png"))[32 if mac else 0:]
        assert frame.shape == (488*scale, 640*scale, 3)
        frames[step] = frame

    def difference(a, b, box):
        x, y, right, bottom = [i*scale for i in box]
        one, two = [frames[n][y:bottom, x:right].astype(np.int16) for n in (a,b)]
        changed = abs(one-two).max(2) > 12
        # Wayland includes the system pointer. Ignore its shape change at
        # release, well to the right of the last selected word.
        if host == "wayland" and (a, b) == ("drag", "release"):
            changed[152*scale-y:180*scale-y, 222*scale-x:241*scale-x] = False
        return float(changed.sum())/scale**2

    # Exclude the toolbar, status and scrollbar. A checked button alone used
    # to pass even when Linux resolved both font variants to the regular face.
    document = (34, 116, 596, 316)
    title = (34, 116, 156, 156)
    field = (25, 332, 166, 370)
    metrics = {}
    for name, box, a, b, minimum in [
        ("bold", title, "title", "bold", 100),
        ("extendBold", title, "mixed", "uniform", 80),
        ("italic", title, "uniform", "italic", 100),
        ("underline", title, "italic", "underline", 40),
        ("newline", document, "lineend", "newline", 2000),
        ("typing", title, "typex", "typexy", 35),
        ("wheel", document, "begin", "wheel", 2500),
        ("replace", document, "previous", "replace", 100),
        ("drag", document, "press", "drag", 1200),
        ("emoji", document, "grapheme", "removeemoji", 100),
        ("crossWrap", (34, 232, 605, 278), "wrapend", "wrapnext", 10),
        ("rounded", field, "square", "round", 15),
        ("capsule", field, "round", "capsule", 60),
        ("editorGlass", document, "clear", "frost", 1800),
        ("findGlass", field, "clear", "frost", 25),
        ("replacementGlass", (177, 332, 313, 370), "clear", "frost", 20),
    ]:
        value = difference(a, b, box)
        assert value > minimum, (host, scale, name, value)
        metrics[name] = value
    for a, b in [("mixed", "undoformat"), ("uniform", "redoformat"), ("underline", "left"),
                 ("newline", "undotype"), ("typexy", "redotype"), ("typexy", "paste"),
                 ("begin", "backwheel"), ("drag", "release"), ("grapheme", "undoemoji"),
                 ("start", "finish")]:
        value = difference(a, b, document)
        assert value < 15, (host, scale, a, b, value)

    ink = {}
    for name in ("left", "center", "right"):
        row = frames[name][116*scale:136*scale, 34*scale:596*scale]
        _, x = np.where(row.max(2) < 150)
        assert x.size > 80 * scale**2, (name, x.size)
        ink[name] = float(x.min()) / scale
    assert ink["left"] < 10 and 225 < ink["center"] < 265 and ink["right"] > 450, ink
    return dict(frames=len(rows), scale=scale, selectionUTF16=selections, changedAreaPt2=metrics,
                firstGlyphXPt=ink, focus=focus)


def verify(folder, host):
    if host == "linux" and folder == ARCHIVE / "linux":
        # The captured failing case must remain distinguishable by the same
        # pixel test used for a new Linux run.
        for a, b in [("title", "bold"), ("uniform", "italic")]:
            before = [rgb(ARCHIVE/"before"/(step+".png"))[116:156, 34:156] for step in (a,b)]
            assert np.array_equal(*before), (a,b)
    if host == "linux":
        return {f"{name}/{scale}": replay(folder/name/str(scale), name, scale)
                for name in ("x11","wayland") for scale in (1,2)}
    result = replay(folder,host,1)
    if host == "mac":
        result["swiftui"] = compare_swiftui(folder, result["selectionUTF16"], expected, (24, 140))
    return result


if __name__ == "__main__":
    run(ARCHIVE, verify)
