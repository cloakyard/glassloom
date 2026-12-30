"""Verify paged AppKit navigation against row IDs, visible bounds and actual painted markers."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np

BASE = runpy.run_path(str(Path(__file__).with_name("verify-outlines.py")))
ROOT = BASE["ROOT"] / "navigation"
TABLE = BASE["TABLE"]
SIDEBAR = BASE["SIDEBAR"]

# Input target, host selection and expected viewport offset in points. The
# 10 pt trailing inset belongs only to a reveal of the final logical row.
TABLE_CASES = {
    "initial": ("", 0, 0), "bottom": ("Wind", 0, 91),
    "first": ("Albums", 1, 0), "last": ("Wind", 13, 91),
    "previous": ("", 12, 91), "top": ("Albums", 12, 0), "return": ("Surf", 12, 57),
    "sorted": ("Tracks", 12, 57), "reverse": ("Tracks, ascending", 12, 57),
    "restored": ("Title", 12, 57), "folder": ("Albums", 1, 0),
    "expanded": ("Albums", 1, 0), "end": ("Wind", 13, 139),
    "child": ("Blue Hour", 14, 24), "closed": ("Albums", 14, 24),
}
SIDEBAR_CASES = {
    "initial": ("", 1, 0), "local": ("Local", 3, 0), "expanded": ("Local", 3, 0),
    "projects": ("Projects", 3, 0), "design": ("Design", 3, 0),
    "deep": ("Icons", 3, 128), "icons": ("Icons", 8, 128),
    "first": ("Inbox", 1, 32), "last": ("Notes", 9, 170), "previous": ("", 8, 170),
    "fold": ("Projects", 8, 74), "stale-child": ("Icons", 8, 74),
    "reopen": ("Projects", 8, 74), "insert": ("", 8, 74), "shared": ("Shared", 10, 32),
    "reverse": ("", 10, 32), "remove": ("", 1, 32), "stale-slot": ("Shared", 1, 32),
    "next": ("", 3, 32),
}


def layout(table, name):
    if table:
        state = "numeric" if name == "sorted" else "expanded" if name in {"end", "child"} else name
        return TABLE["order"](state)
    slots = [0, 1, 2, 0, 3]
    if name not in ("initial", "local"):
        slots.extend([4, 5])
    slots.append(6)
    if name not in {"initial", "local", "expanded", "fold", "stale-child"}:
        slots.extend([7, 9] if name == "projects" else [7, 8, 9])
    if name in ("reverse", "remove", "stale-slot", "next"):
        slots[1:3] = [2, 1]
    if name in ("insert", "shared"):
        slots.insert(1, 10)
    elif name == "reverse":
        slots.insert(3, 10)
    return slots


def table_pixels(folder, name, scale):
    return TABLE["table_rgb"](folder, name, scale)[-264 * scale:]


def verify_frame(folder, table, f, selected, offset, dark, prior, scale=1, *, inactive=None, original=False):
    name = f["step"]
    slots = layout(table, name)
    ids = [i for i in slots if i]
    labels = BASE["NAMES" if table else "FOLDERS"]
    levels = {14: 1, 15: 1} if table else {4: 1, 5: 1, 7: 1, 8: 2, 9: 1}
    rows = f["order"]
    assert len(rows) == len(ids) == f["count"], (name, "row count")
    assert [r["name"] for r in rows] == [labels[i] for i in ids], (name, "logical order")
    assert len(set(r["token"] for r in rows)) == len(rows), (name, "duplicate object")
    if table:
        image = table_pixels(folder, name, scale)
        pitch, origin, start, end, strip = 24, 33, 28, 264, 500
        assert image.shape == (264*scale, 560*scale, 3)
    else:
        image = SIDEBAR["read"](folder / (name + ".png"), scale, metal=True, height=192)
        pitch, origin, start, end, strip = 32, 0, 0, 192, 170
    shown = []
    band = np.zeros(end, dtype=bool)
    tokens = {}
    for index, (row, key) in enumerate(zip(rows, ids)):
        if key in prior:
            assert row["token"] == prior[key], (name, row["name"], "lost identity")
        tokens[key] = row["token"]
        level = levels.get(key, 0)
        assert (row["index"], row["level"], row["selected"]) == (index, level, key == selected), (
            name, row["name"], "logical row state")
        y = origin + slots.index(key) * pitch - offset
        a, b = max(start, y), min(end, y + pitch)
        assert row["visible"] == (b > a), (name, row["name"], "viewport", a, b)
        if b <= a:
            continue
        visible = f["rows"][len(shown)]
        assert visible["token"] == row["token"], (name, "different object on screen")
        assert (visible["y"], visible["height"]) == (a, b-a), (name, row["name"], "clip", a, b, visible)
        if table:
            assert visible["cells"] == [labels[key], BASE["GENRES"][key], BASE["TRACKS"][key]], (name, key)
        shown.append(key)
        if key == selected and name != "initial":
            band[a:b] = True
        x = 31 + (13 if table else 12) * level
        center = y + pitch // 2
        first, last = max(a, center-6), min(b, center+6)
        if last > first:
            expected = [242, 46 if table else 41, key * (16 if table else 23)]
            # At 2× the native title bar draws a one-device-pixel rule
            # over the top of the sidebar, outside the row artwork.
            top = max(first * scale, int(not table and scale == 2))
            pixels = image[top:last*scale, x*scale:(x+1)*scale]
            assert pixels.size > 0
            marker = np.max(abs(pixels - expected), axis=-1)
            assert (marker <= 6).all(), (name, row["name"], "painted identity", marker)
    assert len(shown) == len(f["rows"]), (name, "extra visible row")
    active = name != "initial" and not (table and name == "bottom")
    if table:
        BASE["table_selection"](f, selected, active, ids, shown, original=original)
    else:
        logical = [labels[selected]] if selected in ids else []
        BASE["selection"](f, [labels[selected]] if selected in shown else [], active, logical)
    line = image[:, strip*scale]
    band = np.repeat(band, scale)
    start *= scale
    blue = (line[:, 0] < 45) & (line[:, 1] > 55) & (line[:, 2] > 160)
    assert (blue[start:] != band[start:]).sum() <= 2*scale, (name, "painted selection")
    if not table and name == "initial":
        if inactive is not None:
            color = inactive
        elif scale == 2:
            # Standalone navigation recordings predate the paired sidebar.
            color = [95, 95, 96] if dark else [202, 202, 203]
        else:
            color = [70, 70, 70] if dark else [220, 220, 220]
        assert abs(line[48*scale] - color).max() <= 3, (name, "inactive selection")
    return tokens


def host_selections(folder, table):
    # A scroll-only request must preserve the model, even when no selection
    # is painted. An ignored stale action must not trigger a host callback.
    name = selection = None
    result = {}
    for line in (folder / "app.log").read_text().splitlines():
        if line.startswith("navigation "):
            if name:
                result[name] = selection
            name = line.split()[1]
        elif line.startswith("table " if table else "sidebar "):
            if not table:
                assert name not in ("stale-child", "stale-slot", "deep"), (name, "unexpected callback")
            selection = int(line.split()[1])
    result[name] = selection
    return result


def grade(folder, table, dark, *, retina=False, original=False):
    cases = TABLE_CASES if table else SIDEBAR_CASES
    actions = {k: v[0] for k, v in cases.items() if v[0]}
    frames = BASE["observe"](folder, list(cases), actions)
    assert host_selections(folder, table) == {k: v[1] for k, v in cases.items()}, (folder, "host selection")
    conditions = json.loads((folder / "conditions.json").read_text())
    prior = {}
    scale = 2 if retina else 1
    inactive = None
    if not table:
        # A full outline replay has a SwiftUI sidebar beside navigation.
        # Use its inactive selection for the short, scrolling window too.
        reference = folder.parents[3] / "sidebar" / folder.parent.name / "swiftui"
        if reference.is_dir():
            inactive = SIDEBAR["colors"](reference, False, scale)["inactive"]
    total = visible = 0
    for name, (_, selection, offset) in cases.items():
        env = conditions[name + ".png"]
        assert env["keyWindow"] and env["applicationActive"] and env["scale"] == scale, name
        assert env["reduceTransparency"] is (not retina) and env["reduceMotion"] is (not retina)
        assert not env["increaseContrast"]
        assert ("Dark" in env["appearance"]) == dark
        f = frames[name]
        prior = verify_frame(folder, table, f, selection, offset, dark, prior, scale,
                             inactive=inactive, original=original)
        total += f["count"]
        visible += len(f["rows"])
    return dict(states=len(cases), actions=len(actions), visible=visible, offscreen=total-visible)


def verify(root, *, retina=False):
    # Both checked-in navigation captures predate the visible ancestor cursor.
    snapshots = TABLE["REPO"] / "evidence/performance/table-snapshots/appkit/navigation"
    original = root.resolve() in (ROOT, snapshots)
    return {theme: {control: grade(root / control / theme / "gpui", control == "table", theme == "dark",
                                  retina=retina, original=original)
                    for control in ("table", "sidebar")} for theme in ("light", "dark")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=ROOT)
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--retina", action="store_true",
                        help="Verify 2× windows with standard transparency and motion")
    args = parser.parse_args()
    report = verify(args.root, retina=args.retina)
    path = args.root / "results.json"
    if args.check_recorded:
        assert report == json.loads(path.read_text()), path
    else:
        path.write_text(json.dumps(report, indent=2) + "\n")
    print(report)
