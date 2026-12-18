#!/usr/bin/env python3
"""Compare the macOS Field Notes menu recordings against SwiftUI on the same OS."""
import argparse
import json
from pathlib import Path

from PIL import Image

NOTEBOOK = Path(__file__).resolve().parents[1] / "evidence/interaction/notebook"
SWIFT = NOTEBOOK / "swiftui"
GLASS = NOTEBOOK / "mac/light"
STEPS = ("start pinned sent insert replace hide show inspect close bare tools "
         "select copy cut undo redo paste").split()
NAMES = {"Toggle Sidebar": "Hide Sidebar", "Toggle Toolbar": "Hide Toolbar",
         "Toggle Inspector": "Show Inspector"}
COMMANDS = {"Edit": ["Undo", "Redo", "Cut", "Copy", "Paste", "Select All"],
            "View": list(NAMES), "File": ["Save Snapshot"], "Notebook": ["Pin Note", "Archive Copy"]}


def read(path):
    return json.loads(path.read_text())


def find(menu, title):
    item, = (item for item in menu if item["title"] == title)
    return item


def compare():
    frames = read(SWIFT / "frames.json")
    assert [r["step"] for r in frames] == STEPS
    by_step = {r["step"]: r for r in frames}
    conditions = read(GLASS / "conditions.json")["native-draft.png"]
    for i, r in enumerate(frames):
        step = r["step"]
        assert r["active"] and r["os"] == conditions["os"]
        assert r["reduced"] == conditions["reduceTransparency"] and r["scale"] == conditions["scale"]
        assert r["pinned"] == (i > 0) and r["count"] == [0, 0, 1, 11, 111][min(i, 4)], step
        assert r["sidebar"] == (step != "hide") and r["toolbar"] == (step != "bare"), step
        assert r["title"] == ("" if step in ("cut", "redo") else "North") and r["note"] == "Lake", step
        assert r["selection"] == (0 if step in ("cut", "redo", "paste") else 5), step
        menu = r["menus"]["Notebook"]
        assert find(menu, "Unpin Note" if r["pinned"] else "Pin Note")["enabled"]
        assert find(menu, "Archive Copy")["enabled"] == r["pinned"], step
        with Image.open(SWIFT / (step + ".png")) as image:
            assert image.size == (800 * r["scale"], 460 * r["scale"])
            assert len(image.convert("RGB").getcolors(image.width*image.height)) > 100
    assert not by_step["show"]["inspector"] and by_step["inspect"]["inspector"]
    assert find(by_step["inspect"]["menus"]["View"], "Show Inspector")["enabled"]

    glass = read(GLASS / "native-draft.json")
    matches = {}
    for group, titles in COMMANDS.items():
        for title in titles:
            item = find(frames[0]["menus"][group], NAMES.get(title, title))
            flags = sum(1 << bit for bit, key in enumerate(("shift", "control", "option", "command"), 17)
                        if item[key])
            candidate = find(glass[group], title)
            assert item["key"] and (item["key"], flags) == (candidate["key"], candidate["flags"]), title
            matches[title] = dict(key=item["key"], flags=flags, swiftTitle=item["title"])
    # AppKit validates before dispatch, so native-archive is the first snapshot after Pin.
    for state, enabled in (("disabled", False), ("pin", False), ("archive", True)):
        assert find(read(GLASS / f"native-{state}.json")["Notebook"], "Archive Copy")["enabled"] == enabled
    return dict(frames=len(frames), os=frames[0]["os"], shortcuts=matches,
                swiftInspectorAfterSecondAction=by_step["close"]["inspector"],
                swiftCustomizeEnabledWhileHidden=find(by_step["bare"]["menus"]["View"], "Customize Toolbar…")["enabled"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    result = compare()
    report = SWIFT / "results.json"
    if parser.parse_args().write:
        report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    else:
        assert read(report) == result
    print(result["frames"], "SwiftUI frames,", len(result["shortcuts"]), "matching shortcuts")
