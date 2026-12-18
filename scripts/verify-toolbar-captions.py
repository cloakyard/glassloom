"""Compare title admission, full accessible names and painted submenu positions."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1] / "evidence/interaction/adaptive-toolbar/captions"
TITLES = ["I", "Places", "All Saved Places", "Favoriten und Sammlungen",
          "Reiseziele für die nächsten Sommerferien", "現地で保存した場所", ""]
# Focus target, then vertical center of the selected popup row (client points).
STEPS = {
    "start": ("more", None), "all": ("nav", 64), "tools": ("tools", 88),
    "pin": (2, 88), "share": (4, 136), "english": (4, 136), "german": (4, 136),
    "back": ("tools", 88), "again": (2, 88), "last": (4, 136), "invoke": ("more", None),
    "reopen": ("nav", 64), "previous": (0, 64), "next": (1, 88), "second": ("more", None),
    "cancel-menu": ("nav", 64), "dismiss": ("more", None),
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def pixels(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"), dtype=np.int16)


def title_bounds(frame, scale, limit):
    # Skip traffic lights and stop before the nearest button. Only inspect
    # the text line so a shadow or a menu opening below it cannot count.
    line = frame[round(13*scale):round(39*scale), :round(limit*scale)]
    dark = line[0, round(100*scale)].mean() < 128
    ink = line.min(axis=2) > 125 if dark else line.max(axis=2) < 170
    x = np.flatnonzero(ink.any(axis=0))
    x = x[x >= 90*scale]
    if len(x):
        return [round(float(x[0]/scale), 1), round(float((x[-1]+1)/scale), 1)]


def check_admission(row, commands, case):
    assert row["thresholds"] == [388, 529, 537], row
    widths = set()
    for sample in row["samples"]:
        w = sample["width"]
        widths.add(w)
        count = 6 if w >= 537 else 5 if w >= 529 else 2 if w >= 388 else 0
        assert sample["inline"] == commands[:count], (case, sample)
    assert {387, 388, 528, 529, 536, 537}.issubset(widths), widths
    return widths


def native(root):
    labels = {}
    ranges = {}
    for locale in ("en", "de"):
        folder = root / locale
        rows = read(folder / "titles.json")
        assert [row["title"] for row in rows] == TITLES, folder
        commands = max((s["inline"] for s in rows[0]["samples"]), key=len)
        assert len(set(commands)) == len(commands) == 6, commands
        labels[locale] = commands
        for index, row in enumerate(rows):
            widths = check_admission(row, commands, (locale, index))
            spans = {}
            for w, limit in ((840, 520), (540, 255), (400, 255), (360, 310)):
                assert w in widths
                frame = pixels(folder / f"{index}-{w}.png")
                scale = frame.shape[1] / w
                span = title_bounds(frame, scale, limit)
                assert bool(span) == bool(row["title"]), (locale, index, w, span)
                if span:
                    assert abs(span[0] - 109) <= 2 and span[1] < limit, span
                spans[str(w)] = span
            if row["title"]:
                assert spans["360"] == spans["400"] == spans["540"], spans
            if index == 4:
                assert spans["360"][1] < spans["840"][1], spans
                ranges[locale] = spans
    assert labels["en"] == ["Previous", "Next", "Pin", "Copy", "Share", "Add"]
    assert all(len(de) > len(en) for en, de in zip(labels["en"], labels["de"]))
    return labels, ranges


def selection(frame, scale):
    red, _, blue = frame.transpose(2, 0, 1)
    accent = (blue - red > 52) & (blue > 145)
    menu = accent[round(49*scale):round(161*scale)]
    if menu.sum() < 500*scale**2:
        return None
    # Ignore colored glyph edges. Measure the contiguous blue fill itself.
    cols = np.flatnonzero(menu.sum(axis=0) > 12*scale)
    # A vertical stem can break the fill for a pixel. Keep the gap
    # only when it contains no blue at all, or spans more than 2 pt.
    breaks = np.flatnonzero(np.diff(cols) > 1)
    cuts = [i + 1 for i in breaks if cols[i+1] - cols[i] > 2*scale + 1
            or not menu[:, cols[i]+1:cols[i+1]].any()]
    band = max(np.split(cols, cuts), key=len)
    # A long row of subpixel-antialiased glyphs can contain more than
    # 30 blue fragments, especially behind a translucent child panel.
    rows = np.flatnonzero(menu[:, band].sum(axis=1) > max(30*scale, len(band)*0.48))
    assert len(rows) >= 19*scale
    return [round(float(n/scale), 1) for n in (band[0], band[-1]+1, (rows[0]+rows[-1]+1)/2+round(49*scale))]


def replay(folder, scale, labels, reference):
    states = read(folder / "tree.json")
    assert [s["step"] for s in states] == list(STEPS), folder
    actions = [line for line in (folder / "app.log").read_text(errors="replace").splitlines()
               if line.startswith("action ")]
    assert actions == ["action 360 Share", "action 360 Next"], (folder, actions)
    result = {}
    for state in states:
        step, nodes = state["step"], state["controls"]
        english = step == "english"
        names = labels["en" if english else "de"]
        nav, tools = " / ".join(names[:2]), " / ".join(names[2:5])
        more = "More" if english else "Weitere Aktionen"
        target, y = STEPS[step]
        child = isinstance(target, int)
        expected = names[target] if child else {"nav": nav, "tools": tools, "more": more}[target]
        assert state.get("key", True), (folder, step)
        assert [n["label"] for n in nodes if n["focused"]] == [expected], (folder, step, nodes)
        # Static text on macOS has no enabled action.
        commands = (n for n in nodes if n["role"] != "AXStaticText")
        assert all(n["enabled"] == (n["label"] != names[3]) for n in commands), (folder, step)
        items = [n["label"] for n in nodes if n["role"] in ("AXMenuItem", "menu item")]
        wanted = [nav, tools, names[5]] if y else []
        if child:
            wanted.extend(names[:2] if target < 2 else names[2:5])
        # Keyboard navigation may preview a submenu before Right enters it.
        if target in ("nav", "tools") and len(items) > len(wanted):
            wanted.extend(names[:2] if target == "nav" else names[2:5])
        assert sorted(items) == sorted(wanted), (folder, step, items)
        frame = pixels(folder / f"{step}.png")[-round(280*scale):]
        assert frame.shape[:2] == (round(280*scale), round(360*scale)), (folder, frame.shape)
        title = title_bounds(frame, scale, 310)
        assert title and abs(title[0]-109) <= 3, (folder, step, title)
        # Text metrics differ by system font. The title must fit inside
        # the 232 pt budget and show roughly as much text as the native one.
        if english:
            assert 136 <= title[1] <= 175, (folder, step, title)
        else:
            assert reference[1]-20 <= title[1] <= 245, (folder, step, title)
        row = selection(frame, scale)
        assert bool(row) == bool(y), (folder, step, row)
        if row:
            left, right, center = row
            assert abs(center-y) <= 2, (folder, step, row)
            if english:
                assert 40 <= right-left <= 90 and right < 210, (folder, step, row)
            elif child:
                assert left <= 12 and 170 <= right <= 181, (folder, step, row)
            else:
                assert 181 <= left <= 190 and right >= 348, (folder, step, row)
        result[step] = dict(title=title, selection=row)
    assert result["share"] == result["german"], folder
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", type=Path, default=ROOT / "swiftui")
    parser.add_argument("--record", action="store_true")
    platforms = ("mac", "windows", "linux")
    for platform in platforms:
        parser.add_argument("--" + platform, type=Path)
    args = parser.parse_args()
    labels, ranges = native(args.native)
    print("SwiftUI 14 title and caption combinations, thresholds 388 / 529 / 537 pt")
    results = {"swiftui": ranges}
    paths = {k: getattr(args, k) for k in platforms if getattr(args, k)}
    for platform, path in (paths or {k: ROOT / k for k in platforms}).items():
        if platform == "linux":
            cases = [(f"x11/{s}", s) for s in (1, 1.25, 1.5, 2)]
            cases += [(f"wayland/{t}/{s}", s) for t in ("light", "dark") for s in (1, 2)]
        else:
            cases = [(f"{t}/captions", 1) for t in ("light", "dark")]
        results[platform] = {key: replay(path / key, scale, labels, ranges["de"]["360"])
                             for key, scale in cases}
        print(platform, len(cases)*len(STEPS), "caption and keyboard observations")
    if not paths:
        before = {step: selection(pixels(ROOT / f"before/{step}.png"), 1) for step in ("tools", "share")}
        assert before["share"][1] > before["tools"][0], before
        for platform in platforms:
            frame = pixels(ROOT / f"before/{platform}.png")[-280:]
            span = title_bounds(frame, 1, 310)
            assert span and span[1] > 290, (platform, span)
            before[platform] = span
        results["before"] = before
        summary = ROOT / "results.json"
        if args.record:
            summary.write_text(json.dumps(results, indent=2) + "\n")
        else:
            assert results == read(summary), summary


if __name__ == "__main__":
    main()
