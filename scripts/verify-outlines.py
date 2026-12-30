"""Compare the public AppKit outline hierarchy with painted rows and SwiftUI layouts."""
import argparse
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
TABLE = runpy.run_path(str(HERE / "verify-table.py"))
SIDEBAR = runpy.run_path(str(HERE / "verify-sidebar.py"))
ROOT = TABLE["ROOT"].parent / "outlines"
NAMES = TABLE["NAMES"]
GENRES = "X Folder Ambient Jazz Acoustic Ambient Folk Acoustic Jazz Electronic Folk Ambient Electronic Jazz Jazz Ambient".split()
TRACKS = "0 18 12 8 15 4 11 7 10 14 3 9 6 5 11 7".split()
FOLDERS = ["", "Inbox", "Saved", "Local", "Recent", "Archive", "Projects", "Design", "Icons", "Notes", "Shared"]

TABLE_ACTIONS = {
    "parent": "Albums", "numeric": "Tracks", "reverse": "Tracks, ascending", "restored": "Title",
    "open-click": "Albums", "choose": "Blue Hour", "close-click": "Albums", "selected": "Cascade",
    "hidden": "Hide Genre", "shown": "Show Genre", "manual": "Move to top", "open": "Albums",
    "command-top": "Cascade", "command-middle": "Cascade", "command-bottom": "Cascade",
    "menu-down": "Move down", "menu-up": "Move up",
}
SIDEBAR_ACTIONS = {
    "saved": "Saved", "expanded": "Local", "hidden": "Local", "projects": "Projects",
    "design": "Design", "icons": "Icons", "folded": "Projects", "reopened": "Projects",
}


def observe(folder, steps, actions):
    frames = [json.loads(line) for line in (folder / "outline.jsonl").read_text().splitlines()]
    assert [f["step"] for f in frames] == steps, folder
    assert {f["step"]: f["action"] for f in frames if f["action"]} == actions, folder
    assert len({f["token"] for f in frames}) == 1, (folder, "outline replaced")
    owner = {}
    for f in frames:
        for row in f["rows"]:
            assert owner.setdefault(row["token"], row["name"]) == row["name"], (f["step"], "recycled row")
    return {f["step"]: f for f in frames}


def retained(frames, names, label):
    tokens = []
    for name in names:
        visible = [r["token"] for r in frames[name]["rows"] if r["name"] == label]
        assert len(visible) == 1, (name, label)
        tokens.extend(visible)
    assert len(set(tokens)) == 1, (label, "replaced during reorder", tokens)


def selection(f, selected, active, logical=None, *, cursor=None):
    name = f["step"]
    rows = f["rows"]
    assert [r["name"] for r in rows if r["selected"]] == selected, (name, "visible selection")
    assert f["selected"] == (selected if logical is None else logical), (name, "logical selection")
    focused = [r["name"] for r in rows if r["focused"]]
    target = selected if cursor is None else cursor
    assert focused == (target if active else []), (name, "focus", focused)
    assert f["focused"] == (active and not target), (name, "outline focus")


def table_selection(f, selected, active, order, shown, *, original=False):
    def names(key, ids):
        return [NAMES[key]] if key in ids else []

    cursor = TABLE["cursor_id"](selected, order, original=original)
    selection(f, names(selected, shown), active, names(selected, order), cursor=names(cursor, shown))


def menu(f, hidden):
    name = f["step"]
    expected = []
    if name in TABLE["POPUP"]:
        manual = name in TABLE["COMMANDS"]
        expected = [["Show Genre" if hidden else "Hide Genre", True, name in {"first", "show", "move-first"}],
                    ["Move to top", name != "command-top", name == "move-command"]]
        if manual:
            expected += [["Move up", name != "command-top", False], ["Move down", name != "command-bottom", False]]
    assert f["menu"] == expected, (name, "menu", f["menu"], expected)


def table(folder, reference, dark, *, scale=1, original=False):
    result = TABLE["verify"](folder, reference, "mac", dark, scale)
    states = {**result["frames"], **result["edits"]}
    frames = observe(folder, list(states), TABLE_ACTIONS)
    centers = {r["state"]: r["firstCenter"] for file in ("states", "edits", "moves")
               for r in json.loads((reference / (file + ".json")).read_text())}
    for name, frame in frames.items():
        state = states[name]
        order = TABLE["order"](name)
        shown = state["visible"]
        assert frame["name"] == "Releases" and frame["count"] == len(order), name
        assert [r["name"] for r in frame["rows"]] == [NAMES[i] for i in shown], (name, "virtual rows")
        active = name != "initial" and name not in TABLE["POPUP"]
        table_selection(frame, state["selection"], active, order, shown, original=original)
        hidden = len(state["widths"]) == 2
        menu(frame, hidden)
        headers = ["Title", "Tracks"] if hidden else ["Title", "Genre", "Tracks"]
        if name in ("numeric", "reverse"):
            headers[-1] += ", descending" if name == "reverse" else ", ascending"
        elif state.get("sort") != "manual":
            headers[0] += ", ascending"
        assert [h[:2] for h in frame["headers"]] == [[h, i] for i, h in enumerate(headers)], (name, frame["headers"])
        for header, width in zip(frame["headers"], state["widths"]):
            assert abs(header[2] - width) <= 1, (name, header, width)
        center = centers.get(name, centers["edge-drop"] if name in {
            "edge-pending", "edge-bottom", "command-bottom", "command-dismiss"} else centers["manual"])
        for i, row in zip(shown, frame["rows"]):
            assert row["index"] == order.index(i) and row["level"] == int(i in (14, 15)), (name, row)
            assert row["expanded"] == ((14 in order) if i == 1 else None), (name, "disclosure", row)
            cells = [NAMES[i], TRACKS[i]] if hidden else [NAMES[i], GENRES[i], TRACKS[i]]
            assert row["cells"] == cells, (name, "cell contents", row, cells)
            y = center + 24 * row["index"] - 64
            top, bottom = max(28, y - 12), min(264, y + 12)
            assert abs(row["y"] - top) <= 1 and abs(row["height"] - (bottom - top)) <= 1, (name, "clip", row)
    retained(frames, ["next", "numeric", "reverse", "restored"], "Cascade")
    retained(frames, ["manual", "menu-down", "menu-up"], "Cascade")
    return dict(steps=len(frames), actions=len(TABLE_ACTIONS), observed_rows=sum(len(f["rows"]) for f in frames.values()))


def sidebar(root, theme, *, scale=1):
    folder, reference = root / "gpui", root / "swiftui"
    native = json.loads((reference / "conditions.json").read_text())
    windows = json.loads((folder / "conditions.json").read_text())
    assert native["scale"] == scale and native["keyWindow"]
    reduced = scale == 1
    assert native["reduceTransparency"] is reduced and native["reduceMotion"] is reduced
    assert not native["increaseContrast"]
    assert native["appearance"] == ("NSAppearanceNameDarkAqua" if theme == "dark" else "NSAppearanceNameAqua")
    for name in SIDEBAR["STEPS"]:
        w = windows[name + ".png"]
        assert w["applicationActive"] and w["mainWindow"] and all(w[k] == v for k, v in native.items()), name
    frames = observe(folder, SIDEBAR["STEPS"], SIDEBAR_ACTIONS)
    for name, current in zip(SIDEBAR["STEPS"], SIDEBAR["SELECTIONS"]):
        frame = frames[name]
        layout, expanded = SIDEBAR["layout"](name)
        shown = [i for i in layout if i]
        assert frame["headings"] == ["Favorites", "Library"] and frame["count"] == len(shown), (name, frame)
        assert [r["name"] for r in frame["rows"]] == [FOLDERS[i] for i in shown], (name, "sidebar rows")
        selection(frame, [FOLDERS[current]] if current in shown else [], name != "initial")
        for i, row in zip(shown, frame["rows"]):
            assert row["level"] == {4: 1, 5: 1, 7: 1, 8: 2, 9: 1}.get(i, 0), (name, row)
            assert row["index"] == shown.index(i) and row["expanded"] == expanded.get(i), (name, row)
            assert row["y"] == layout.index(i) * 32 and row["height"] == 32, (name, row)
    retained(frames, ["saved", "moved", "inserted", "removed", "original"], "Saved")
    # Measure one SwiftUI palette per appearance, then check every other
    # native frame and every Glassloom frame against that same palette.
    palette = SIDEBAR["colors"](reference, False, scale)
    native_pixels = SIDEBAR["inspect"](reference, scale, theme, native=True, palette=palette)
    painted = SIDEBAR["inspect"](folder, scale, theme, metal=True, palette=palette)
    return dict(steps=len(frames), actions=len(SIDEBAR_ACTIONS), swiftui=palette, gpui=SIDEBAR["colors"](folder, True, scale),
                **SIDEBAR["compare"](native_pixels, painted))


def verify(root, reference, *, retina=False):
    scale = 2 if retina else 1
    results = {}
    for theme in ("light", "dark"):
        results[theme] = dict(
            # The checked-in trace predates the visible ancestor cursor.
            table=table(root / "table" / theme / "gpui", reference / theme / "swiftui", theme == "dark",
                        scale=scale, original=root.resolve() == ROOT),
            sidebar=sidebar(root / "sidebar" / theme, theme, scale=scale))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=ROOT)
    parser.add_argument("--reference", type=Path, default=TABLE["ROOT"] / "mac")
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--retina", action="store_true",
                        help="Verify 2× windows with standard transparency and motion")
    args = parser.parse_args()
    report = verify(args.root, args.reference, retina=args.retina)
    path = args.root / "results.json"
    if args.check_recorded:
        assert json.loads(path.read_text()) == report, path
    else:
        path.write_text(json.dumps(report, indent=2) + "\n")
    print(report)
