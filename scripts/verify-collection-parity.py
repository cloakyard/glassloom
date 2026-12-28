#!/usr/bin/env python3
"""Regrade sidebar and transparent groups using SwiftUI pixels and independent accessibility logs."""
import argparse
import copy
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
PROOF = HERE.parent / "evidence/verification/collections"
THEMES = ("light", "dark")
ENGINES = {"chromium", "webkit", "firefox"}


def study(name):
    return runpy.run_path(str(HERE / f"verify-{name}.py"))


def read(path):
    return json.loads(path.read_bytes())


WIN = study("windows-layouts")
FORM = WIN["FORM"]
SIDE = WIN["SIDEBAR"]
BASE = SIDE["REFERENCE"]
SPEECH = study("sidebar-speech")
OUTLINE = study("outline-navigation")
CLIENT = study("outline-client")
LIBRARY = study("library-actions")


def deletion():
    # A separate deletion study exposes the Linux section heading and the
    # selection after a selected item is removed, before another Down press.
    base = LIBRARY["ARCHIVE"]
    for theme in THEMES:
        native = base/theme/"swiftui"
        assert read(native/"observations.json")["os"].startswith("Version 27.")
        for host in ("swiftui", "gpui", *LIBRARY["LINUX"]):
            linux = host in LIBRARY["LINUX"]
            folder = base/"linux"/theme/host if linux else base/theme/host
            LIBRARY["grade"](folder, host, theme)
            if not linux:
                continue
            for row in read(folder/"observations.json")["states"]:
                if row["state"] not in ("selected", "removed", "navigate"):
                    continue
                headings = [n for n in row["elements"] if n["role"] == "heading"]
                assert len(headings) == 1 and headings[0]["names"] == ["Places"]
                _, y, _, height = headings[0]["rect"]
                assert y == 92 and height == 32
                items = [n for n in row["elements"] if n["role"] == "tree item"]
                labels = ["Lake", "Lagoon", "Larch", "Pine"] if row["state"] == "selected" else ["Lake", "Lagoon", "Pine"]
                assert [n["names"] for n in items] == [[label] for label in labels]
                assert all(n["rect"][1] == y+(i+1)*height for i, n in enumerate(items))
    print("Places: 24 Linux heading and item-order observations through selection, deletion and recovery")


def desktop():
    references = {}
    scores = []
    for theme in THEMES:
        sidebar = SIDE["mac"](BASE, theme)
        assert sidebar["os"].startswith("Version 27.")
        scores.append(sidebar["score"])
        linux = SIDE["linux"](BASE/"linux"/theme, theme)
        assert len(linux) == 4
        scores.extend(row["score"] for row in linux.values())
        # Older Mac implementation traces supplement the 27.x SwiftUI pixel comparison.
        folder = OUTLINE["BASE"]["ROOT"]/"sidebar"/theme/"gpui"
        base = OUTLINE["BASE"]
        frames = base["observe"](folder, SIDE["STEPS"], base["SIDEBAR_ACTIONS"])
        for name, state in sidebar["swiftui"]["states"].items():
            frame = frames[name]
            assert frame["headings"] == ["Favorites", "Library"]
            ids = [i for i in state["rows"] if i]
            assert [n["name"] for n in frame["rows"]] == [base["FOLDERS"][i] for i in ids]
            selected = SIDE["SELECTIONS"][SIDE["STEPS"].index(name)]
            base["selection"](frame, [base["FOLDERS"][selected]] if selected in ids else [], name != "initial")
        base["retained"](frames, SIDE["STEPS"][1:6], "Saved")
        page = OUTLINE["grade"](OUTLINE["ROOT"]/"sidebar"/theme/"gpui", False, theme == "dark")
        assert page == read(OUTLINE["ROOT"]/"results.json")[theme]["sidebar"]

        forms = FORM["REFERENCE"]
        form = FORM["mac"](forms, theme)
        assert form["os"].startswith("Version 27.")
        assert FORM["linux"](forms/"linux"/theme, theme) == read(forms/"linux"/theme/"results.json")
        references[theme] = (sidebar["swiftui"]["states"], form["swiftui"]["states"])

    assert CLIENT["grade"](CLIENT["ROOT"], "sidebar")["checkpoints"] == 7
    speech = SPEECH["verify"](SPEECH["ROOT"])
    assert speech == read(SPEECH["ROOT"]/"summary.json")
    assert sum(r["focused"] for r in speech.values()) == 44
    assert sum(r["spoken"] for r in speech.values()) == 42
    scores.append(WIN["sidebar"](BASE/"windows/light", BASE/"light/swiftui")["score"])
    WIN["form"](forms/"windows/light", forms/"light/swiftui")
    assert len(scores) == 11 and all(r["matched_states"] == 20 for r in scores)
    print("Desktop: 220 sidebar states, header and badge differences up to",
          max(r["max_header_center_error_pt"] for r in scores), max(r["max_badge_edge_error_pt"] for r in scores), "pt")
    print("Mac: 40 outline states, 38 paged states, 7 external AX checks. Linux: 44 focused, 42 spoken")
    scroll = {}
    for height, folder in [(192, "scroll"), (215, "scroll-215")]:
        source = BASE/folder
        result = WIN["scroll"](source/"windows/light", source/"light/swiftui", height)
        assert result["max_offset_error"] == 0
        scroll[str(height)] = {step: row["swiftui"]["offset"] for step, row in result["states"].items()}
    deletion()
    return references, scroll


def row_states(records, reference):
    assert list(records) == SIDE["STEPS"]
    for step, selected in zip(SIDE["STEPS"], SIDE["SELECTIONS"]):
        view, native = records[step], reference[step]
        order = native["rows"]
        labels = [WIN["LABELS"][i] + (" "+str(SIDE["BADGES"][i]) if i in SIDE["BADGES"] else "")
                  for i in order if i]
        assert view["labels"] == labels and view["headings"] == ["Favorites", "Library"], step
        assert view["rectangles"] and view["saved"] and view["order"] == ",".join(map(str, order)), step
        assert view["bound"] == selected and view["center"] == native["highlight_y"], step
        assert view["selected"] == ([selected] if selected in order else []), step
        cursor = selected if selected in order else {4: 3, 7: 6}[selected]
        assert view["stops"] == [cursor] and view["focus"] == (0 if step == "initial" else cursor), step
        assert view["local"] == str(SIDE["layout"](step)[1][3]).lower()


def recovery(row):
    assert row["retained"] and row["manual"] == 110 and row["external"] == ["outside", 110]
    assert row["changes"] == []
    for name, key in (("start","1"), ("moved","1"), ("last","11"), ("removed","0")):
        item, top, bottom = row[name]
        assert item == key and 0 <= top < bottom <= 126 and bottom-top == 32, (name, row[name])


def browser(row, reference):
    states, tiles = reference
    row_states(row["sidebar"], states)
    recovery(row["short"])
    assert row["fit"] == [[96, 96, 0], [95, 106, 11], [96, 96, 0],
                          [100, 100, 0], [128, 128, 0], [64, 106, 42]]
    fields = row["fields"]
    orders = ["Saved Inbox", "Shared Saved Inbox", "Saved Inbox", "Inbox Saved"]
    assert fields["reports"] == [[o.split(), True, True, "Cliff walk", 1, 6, "backward"] for o in orders]
    assert fields["rejected"] and fields["unchanged"] and fields["empty"]
    group = row["groups"]
    assert group["focus"] == ["group-a", "group-b", "sibling", "group-b"]
    for name in ("wide", "compact", "mirrored", "restored"):
        expected = tiles["wide" if name == "restored" else name]["tiles"]
        assert group["result"][name] == {key: expected[key] for key in ("group-a", "group-b", "sibling")}
    assert row["touch"] == dict(coarse=True, height=44, level="2", size="2", position="1",
                                selected=["recent", "recent"], empty=["recent", "folders"],
                                restored=["recent", "recent"], parent=["local", "local"],
                                changes=["saved", "recent", "local"])


def negative(row, reference):
    corruptions = [
        ("sidebar", "inserted", "headings", ["Library", "Favorites"]),
        ("sidebar", "hidden", "selected", [4]),
        ("sidebar", "folded", "stops", [6, 7]),
        ("sidebar", "moved", "saved", False),
        ("short", "removed", ["0", -226, -194]),
        ("fit", 2, [96, 106, 10]),
        ("fields", "reports", 1, []),
        ("groups", "result", "compact", "group-a", [0, 0, 0, 0]),
        ("touch", "height", 32),
    ]
    for *path, key, bad in corruptions:
        altered = copy.deepcopy(row)
        target = altered
        for part in path:
            target = target[part]
        target[key] = bad
        try:
            browser(altered, reference)
        except AssertionError:
            continue
        raise AssertionError(("accepted corrupted observation", path, key))
    print("Rejected", len(corruptions), "corrupted checkpoints")


def web(report, references, scroll):
    before = read(PROOF/"before.json")
    assert set(report) == set(before) == ENGINES
    for engine, runs in report.items():
        for theme in THEMES:
            assert before[engine][theme]["short"]["removed"] == ["0", -226, -194]
            browser(runs[theme], references[theme])
        for height, offsets in scroll.items():
            actual = runs["light"]["scroll"][height]
            assert list(actual) == list(offsets)
            for step, offset in offsets.items():
                selected = WIN["SHORT"][step]
                assert actual[step] == [selected, offset, 0 if step == "initial" else selected], (engine, height, step)
            old = before[engine]["light"]["scroll"][height]["projects"]
            assert old[1]+10 == offsets["projects"]
    print("Web: 120 sidebar states, 72 scroll offsets, 24 keyed edits, 24 group layouts and 6 touch runs")
    negative(report["chromium"]["light"], references["light"])


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with Python assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", type=Path, default=PROOF/"web.json")
    web(read(parser.parse_args().web), *desktop())
