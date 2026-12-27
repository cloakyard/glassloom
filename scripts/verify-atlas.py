#!/usr/bin/env python3
"""Check Atlas against the note, keyboard sequence, accessibility tree and actual pixels."""
from functools import partial

import numpy as np

from studio_capture import ROOT, changes_at, read_rows, rgb, run, step_list
from studio_editor import NOTE, compare_swiftui, title_bounds

ARCHIVE = ROOT / "evidence/interaction/atlas"
STEPS = step_list("atlas")
until = partial(changes_at, STEPS)
TABS = ["Notes", "Route", "Weather", "Tides"]


def expected(step):
    def insert(value):
        return NOTE[:10] + "\n" + value + NOTE[10:]

    return until(step, ("start", NOTE), ("newline", insert("")), ("typex", insert("x")),
                 ("typexy", insert("xy")), ("cut", NOTE[10:]), ("uncut", insert("xy")),
                 ("undo", insert("")), ("undoagain", NOTE))


def check_edits(folder):
    records = [line.split("\t") for line in (folder / "edits.tsv").read_text(encoding="utf-8").splitlines()]
    assert [r[0] for r in records] == STEPS
    selections = {}
    for step, a, b, undo, redo, align, spans, data in records:
        assert bytes.fromhex(data).decode() == expected(step), (step, "text")
        assert (align, spans) == ("left", ""), step
        history = until(step, ("start", "00"), ("newline", "10"), ("uncut", "11"), ("undoagain", "01"))
        assert undo + redo == history, (step, undo, redo)
        target = until(step, ("start", 0), ("title", [0, 10]), ("lineend", 10),
                       ("newline", 11), ("typex", 12), ("typexy", 13), ("top", 0),
                       ("across", [0, 11]), ("two", [0, 13]), ("cut", 0), ("uncut", [0, 13]),
                       ("focus", 0), ("end", 306), ("tail", [298, 306]), ("undo", 11),
                       ("undoagain", 10), ("finish", 0))
        selections[step] = [int(a), int(b)]
        if isinstance(target, int):
            target = [target, target]
        assert selections[step] == target, (step, selections[step], target)
    return selections


def destination(step):
    return until(step, ("start", 0), ("route", 1), ("weather", 2), ("tides", 3), ("wrap", 0),
                 ("back", 3), ("first", 0), ("last", 3), ("hide", 0), ("restore", 3),
                 ("west", 1), ("swapped", 0), ("return", 1), ("compactweather", 2),
                 ("compacttides", 3), ("compactwrap", 0))


def options(step):
    enabled = set()
    for start, end, option in [
        ("padded", "desktop", "Padded"), ("room", "fit", "Padded"),
        ("mini", "clear", "Mini"), ("collapsed", "expand", "Mini"),
        ("reorder", "order", "Swap"), ("hide", "restore", "Hide"),
        ("narrow", "wide", "Slim"), ("cover", "stack", "Overlay"),
        ("mirror", "beside", "Flip"), ("frost", "original", "Frost"),
    ]:
        if STEPS.index(start) <= STEPS.index(step) < STEPS.index(end):
            enabled.add(option)
    return enabled


def check_tree(row, selection, names, selected, enabled):
    step = row["state"]
    nodes = row["controls"]
    assert not row["assisted"]
    groups = ["Logbook"] if "Hide" in enabled else ["Logbook", "Forecast"]
    assert [n["name"] for n in nodes if n["role"] == "page tab list"] == groups, step
    tabs = [n for n in nodes if n["role"] == "page tab"]
    assert [n["name"] for n in tabs] == names, step
    assert [n["name"] for n in tabs if n["selected"]] == [selected], step
    assert {n["name"] for n in nodes if n.get("checked")} == enabled, step
    assert [n["name"] for n in nodes if n["role"] == "button"] == ["Next stop"], step
    entries = [n for n in nodes if n["role"] == "entry"]
    assert len(entries) == int(selected == "Notes"), step
    if entries:
        value = expected(step)
        assert entries[0]["name"] == "Journal" and entries[0]["value"] == value, step
        # AT-SPI counts Unicode scalars, including the wave as a single character.
        a, b = [len(value.encode("utf-16-le")[:2*i].decode("utf-16-le")) for i in selection]
        assert entries[0].get("selection") == ([a, b] if a != b else None), step
    focus = until(step, ("start", "Journal"), ("route", selected), ("inline", "Next stop"),
                  ("compactweather", selected), ("focus", "Journal"))
    assert [n["name"] for n in nodes if n["focused"]] == [focus], (step, focus)
    return focus


def crop(frame, scale, box):
    x, y, right, bottom = [v*scale for v in box]
    return frame[y:bottom, x:right]


def mask(frame, color, tolerance=6):
    return abs(frame.astype(np.int16) - np.array(color, dtype=np.int16)).max(2) <= tolerance


def check_bar(frame, scale, step, names, selected, enabled, *, solid=False):
    bar = crop(frame, scale, (0, 458, 704, 490))
    centers = [189, 515] if "Hide" in enabled else (
        [82, 188, 298, 405] if "Mini" in enabled else [108, 269, 435, 595])
    index = names.index(selected)
    if solid:
        # The Web tour and original desktop recordings use a solid fill.
        _, x = np.where(mask(bar, [17, 93, 175]))
        assert x.size > 1350*scale**2, (step, x.size)
        center = float(np.median(x))/scale
    else:
        # Locate saturated blue lettering independently of the expected
        # destination. Exclude the focus rim and the inline accessory.
        right = 457 if "Mini" in enabled else 674
        r, g, b = crop(bar, scale, (0, 5, right, 27)).astype(np.int16).transpose(2, 0, 1)
        _, x = np.where((b > 168) & (r < 55) & (g < 128) & (b-g > 68) & (g-r > 36))
        assert 12 < x.size/scale**2 < 420, (step, selected, x.size)
        # Subpixel antialiasing can leave isolated blue fringes on
        # black text. A second selected label must still fail.
        core = x[abs(x-np.median(x)) <= 36*scale]
        assert core.size >= 0.8*x.size, (step, "multiple accents")
        x = core
        assert 14 < np.ptp(x)/scale < 68, (step, "split or missing accent")
        center = float(x.min() + x.max() + 1)/(2*scale)
        # A label alone cannot pass. Compare the two faces just inside
        # their common edge, away from text and the background gradient.
        other = centers[index ^ 1]
        seam = (centers[index]+other)//2
        def face(at):
            return np.median(crop(bar, scale, (at-4, 9, at+4, 23)).mean(2))
        direction = 1 if centers[index] > other else -1
        contrast = face(seam+direction*14) - face(seam-direction*14)
        assert contrast > 4, (step, selected, "neutral selection", contrast)
    assert abs(center - centers[index]) <= 4, (step, selected, center)
    return center


def check_chart(frame, scale, step, page, enabled):
    # The last band of the sea runs along the primary view's lower edge.
    # In an overlay only its two rounded corners may remain unobscured.
    mini = "Mini" in enabled
    bottom = 444 if mini else 382
    chart = crop(frame, scale, (0, 100, 704, bottom))
    sea = mask(chart, [20, 62, 91])
    # Reject isolated antialiased pixels from text in the detail pane.
    y, x = np.where(sea[1:, 1:] & sea[:-1, 1:] & sea[1:, :-1] & sea[:-1, :-1])
    assert x.size > 20*scale**2, (step, x.size)
    measured = [int(x.min())/scale, int(x.max()+2)/scale, int(y.max()+2)/scale + 100]
    if "Slim" in enabled:
        left, right = 194, 510
        if "Overlay" in enabled:
            placement = "bottom overlay" if mini else "trailing overlay"
        else:
            bottom = 326 if mini else 278
            placement = "below"
    else:
        left, right = (242, 680) if "Flip" in enabled else (24, 462)
        placement = "beside"
    assert all(abs(a-b) <= 3 for a, b in zip(measured, [left, right, bottom])), (step, measured)
    # The sun is covered only by the right hand overlay. The sky at its
    # opposite corner separately identifies the active chart.
    sun = crop(frame, scale, (right-92, 124, right-36, 180))
    visible = mask(sun, [255, 231, 169]).sum()/scale**2
    assert (visible > 2250 if step != "cover" else visible < 100), (step, visible)
    if step != "mirror":
        sky = frame[107*scale, (left+8)*scale].astype(int)
        assert abs(sky - [None, [26, 105, 147], [144, 62, 73], [55, 59, 120]][page]).max() < 13, (step, sky)
    return dict(placement=placement, primaryLeftRightBottomPt=measured)


def replay(folder, host, scale, *, solid=False):
    print(host, scale, flush=True)
    rows, conditions = read_rows(folder, host, STEPS)
    selections = check_edits(folder)
    frames, focus, charts, centers = {}, {}, {}, {}
    for row in rows:
        step = row["state"]
        assert row["title"] == "Atlas" and row["windows"] == 1, row["title"]
        page = destination(step)
        enabled = options(step)
        names = TABS[:2] if "Hide" in enabled else TABS.copy()
        if "Swap" in enabled:
            names[:2] = reversed(names[:2])
        if host == "mac":
            info = conditions[step + ".png"]
            assert info["applicationActive"] and info["keyWindow"] and info["scale"] == scale
        elif host == "windows":
            assert row["dpi"] == 96 and row["size"] == [704, 512]
        else:
            focus[step] = check_tree(row, selections[step], names, TABS[page], enabled)
        frame = rgb(folder/(step+".png"))[32 if host == "mac" else 0:]
        assert frame.shape == (512*scale, 704*scale, 3), (step, frame.shape)
        centers[step] = check_bar(frame, scale, step, names, TABS[page], enabled, solid=solid)
        if page:
            charts[step] = check_chart(frame, scale, step, page, enabled)
        frames[step] = frame

    def difference(a, b, box):
        one, two = [crop(frames[n], scale, box).astype(np.int16) for n in (a, b)]
        return float((abs(one-two).max(2) > 12).sum())/scale**2

    document = (56, 120, 648, 336)
    metrics = {}
    for name, box, a, b, minimum in [
        ("titleInset", document, "title", "padded", 1500),
        ("lastLineInset", document, "tail", "room", 1500),
        ("newline", document, "lineend", "newline", 1800),
        ("cut", document, "two", "cut", 2000),
        ("mirror", (194, 100, 510, 382), "cover", "mirror", 4000),
        ("inlineCount", (488, 460, 539, 489), "mini", "inline", 45),
        ("expandedStop", (56, 400, 228, 431), "frost", "next", 140),
        ("firstLeg", (194, 205, 510, 325), "mini", "inline", 2200),
        ("secondLeg", (24, 205, 462, 380), "frost", "next", 2200),
        ("returnLeg", (24, 205, 462, 440), "collapsed", "roundtrip", 2200),
        ("barGlass", (38, 400, 660, 452), "clear", "frost", 700),
        ("detailGlass", (480, 125, 667, 365), "clear", "frost", 700),
    ]:
        value = difference(a, b, box)
        assert value > minimum, (host, scale, name, value)
        metrics[name] = value

    for a, b in [("title", "desktop"), ("tail", "fit"), ("two", "uncut"), ("start", "finish")]:
        value = difference(a, b, document)
        assert value < 18, (host, scale, a, b, value)

    bounds = {}
    for step in ("title", "padded", "tail", "room"):
        field = crop(frames[step], scale, document)
        # Exclude the wave emoji and antialiased edges of the other lines.
        y, x = np.where(mask(field, [186, 214, 251], tolerance=1))
        assert x.size > 400 * scale**2, (step, x.size)
        bounds[step] = [int(x.min())/scale, int(y.min())/scale,
                        int(np.ptp(x)+1)/scale, int(np.ptp(y)+1)/scale]
    for step, (x, y, width, height) in bounds.items():
        padded = step in ("padded", "room")
        assert abs(x - (11 if padded else 5)) <= 1, (host, step, bounds[step])
        assert abs(height - (20 if padded else 17)) <= 1, (host, step, bounds[step])
        assert (180 < y < 201 if step in ("tail", "room") else abs(y - (8 if padded else 0)) <= 1)
        assert 40 < width < 90, (step, width)
    title = title_bounds(*(crop(frames[n], scale, document) for n in ("start", "title")), scale)
    x, y, width, height = title
    assert abs(x-5) <= 1 and y <= 1 and 58 <= width <= 76 and abs(height-17) <= 1, title
    return dict(titleBoundsPt=title, frames=len(rows), scale=scale, selectionUTF16=selections, changedAreaPt2=metrics,
                solidHighlightPt=bounds, selectedTabCenterXPt=centers, charts=charts, focus=focus)


def first_lines(field):
    """Dark ink on each of the three short lines before the first blank line."""
    ink = field[:65, :180].max(2) < 150
    rows = np.flatnonzero(ink.any(axis=1))
    groups = np.split(rows, np.flatnonzero(np.diff(rows) > 1) + 1)
    assert len(groups) == 3, groups
    boxes = []
    for group in groups:
        x = np.where(ink[group])[1]
        assert len(x) > 60
        boxes.append([int(x.min()), int(group.min()), int(np.ptp(x)+1), int(np.ptp(group)+1)])
    return boxes


def verify(folder, host, *, archived=False):
    # The December 14 captures predate adaptive selection. Choose their
    # style by provenance, never by retrying a failed lettering check.
    solid = archived and folder == ARCHIVE / host
    if host == "linux":
        return {f"{name}/{scale}": replay(folder/name/str(scale), name, scale, solid=solid)
                for name in ("x11", "wayland") for scale in (1, 2)}
    result = replay(folder, host, 1, solid=solid)
    if host == "mac":
        swiftui = compare_swiftui(folder, result["selectionUTF16"], expected, (56, 152))
        title = swiftui["title"]
        assert result["titleBoundsPt"] == title["glassloomBoundsPt"]
        delta = [a-b for a, b in zip(title["glassloomBoundsPt"], title["swiftuiBoundsPt"])]
        assert max(map(abs, delta)) <= 2, delta
        title["deltaPt"] = delta
        native = first_lines(rgb(folder/"swiftui/start.png"))
        actual = first_lines(rgb(folder/"start.png")[152:368, 56:648])
        assert np.abs(np.array(native)-actual).max() <= 2, (native, actual)
        swiftui["start"].update(swiftuiInkPt=native, glassloomInkPt=actual)
        result["swiftui"] = swiftui
    return result


def web(folder, scale):
    """Reuse the desktop chart masks and tab geometry for the Web tour."""
    from studio_capture import load
    reference = load(ARCHIVE / "mac/results.json")
    frames = {}
    centers, edges, placements = [], [], set()
    for step in STEPS[STEPS.index("route"):STEPS.index("compactwrap")+1]:
        frame = rgb(folder/(step+".png"))
        assert frame.shape == (512*scale, 704*scale, 3), (step, frame.shape)
        page, enabled = destination(step), options(step)
        names = TABS[:2] if "Hide" in enabled else TABS.copy()
        if "Swap" in enabled:
            names[:2] = reversed(names[:2])
        center = check_bar(frame, scale, step, names, TABS[page], enabled, solid=True)
        centers.append(abs(center-reference["selectedTabCenterXPt"][step]))
        if page:
            chart = check_chart(frame, scale, step, page, enabled)
            recorded = reference["charts"][step]
            assert chart["placement"] == recorded["placement"], step
            placements.add(chart["placement"])
            edges.append(max(abs(a-b) for a, b in zip(chart["primaryLeftRightBottomPt"], recorded["primaryLeftRightBottomPt"])))
        if step in ("clear", "frost"):
            frames[step] = frame
    assert max(centers) <= 4 and max(edges) <= 3, (centers, edges)
    changes = {}
    for name, box in [("bar", (38, 400, 660, 452)), ("detail", (480, 125, 667, 365))]:
        a, b = (crop(frames[s], scale, box).astype(np.int16) for s in ("clear", "frost"))
        changes[name] = float((abs(a-b).max(2) > 12).sum())/scale**2
        assert changes[name] > 700, (name, changes)
    return dict(states=len(centers), charts=len(edges), placements=sorted(placements),
                max_center_error_pt=max(centers), max_edge_error_pt=max(edges), changed_area_pt2=changes)


if __name__ == "__main__":
    import sys
    if sys.argv[1:2] == ["--web"]:
        import json
        from pathlib import Path
        print(json.dumps(web(Path(sys.argv[2]), int(sys.argv[3]))))
    else:
        # Only a no-argument comparison with saved receipts grades the
        # old fill. Explicit inputs and new receipts stay adaptive.
        run(ARCHIVE, partial(verify, archived=len(sys.argv) == 1))
