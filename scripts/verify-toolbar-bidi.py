"""Check mixed-script titles against isolated runs, full names and invoked commands."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np

HERE = Path(__file__).resolve().parent
CAPTIONS = runpy.run_path(str(HERE / "verify-toolbar-captions.py"))
ROOT = CAPTIONS["ROOT"].parent / "bidi"
TABLE = HERE.parent / "crates/glassloom/examples/adaptive_toolbar/bidi.tsv"
read, pixels = CAPTIONS["read"], CAPTIONS["pixels"]
TITLES = ("Places", "City", "Trip", "Mixed", "Dots")
ACTIONS = ("Previous", "Next", "Pin", "Copy", "Share", "Add")
# Each step specifies the language, displayed title and keyboard target.
STEPS = {
    "start": ("ar", "Places", "More"), "ar-city": ("ar", "City", "More"),
    "trip": ("ar", "Trip", "More"), "ar-mixed": ("ar", "Mixed", "More"),
    "dots": ("ar", "Dots", "More"), "change": ("he", "Dots", "More"),
    "he-mixed": ("he", "Mixed", "More"), "he-city": ("he", "City", "More"),
    "he-long": ("he", "Places", "More"), "ar-long": ("ar", "Places", "More"),
    **{step: (lang, "Places", target) for lang, steps in [
        ("ar", [("all", "Nav"), ("tools", "Tools"), ("pin", "Pin"), ("share", "Share")]),
        ("he", [("he-share", "Share")]),
        ("ar", [("ar-share", "Share"), ("invoke", "More")]),
        ("he", [("hebrew", "More"), ("open", "Nav"), ("previous", "Previous"), ("next", "Next"),
                ("second", "More"), ("again", "Nav"), ("organize", "Tools"), ("pin-again", "Pin"),
                ("last", "Share"), ("return", "Tools"), ("dismiss", "More")]),
    ] for step, target in steps},
}


def translations():
    data = {"ar": {}, "he": {}}
    for row in TABLE.read_text(encoding="utf-8").splitlines():
        key, ar, he = row.split("\t")
        data["ar"][key], data["he"][key] = ar, he
    for names in data.values():
        names["Nav"] = " / ".join(names[key] for key in ACTIONS[:2])
        names["Tools"] = " / ".join(names[key] for key in ACTIONS[2:5])
    return data


def title_ink(frame, scale):
    # Keep physical left-to-right coordinates. Suppress the menu shadow
    # and exclude the native traffic lights on the right.
    region = frame[round(11*scale):round(41*scale), round(80*scale):round(264*scale)]
    gray = region.mean(axis=2)
    contrast = np.maximum(abs(gray - np.median(gray)) - 40, 0)
    x = np.flatnonzero(contrast.max(axis=0) > 38)
    assert len(x), "No visible title"
    start, end = int(x[0]), int(x[-1]+1)
    bounds = [round(80 + t / scale, 1) for t in (start, end)]
    assert 248 <= bounds[1] <= 256, bounds
    return contrast[:, start:end], bounds


def edge_match(line, sample, scale, right):
    """Compare against the same desktop's raster, allowing fractional glyph placement."""
    if right:
        line, sample = line[:, ::-1], sample[:, ::-1]
    w = sample.shape[1]
    assert line.shape[1] >= w
    margin = round(2*scale)
    # A fallback font can move the baseline slightly when a second
    # script joins the line. Allow the same small offset on both axes.
    windows = np.lib.stride_tricks.sliding_window_view(
        np.pad(line[:, :w+margin], ((margin, margin), (margin, 0))), sample.shape)
    similarity = (windows * sample).sum(axis=(-2, -1)) / np.sqrt(
        (windows**2).sum(axis=(-2, -1)) * (sample**2).sum() + 1)
    return round(float(similarity.max()), 3)


def check_order(ink, scale, case):
    # In both languages the first city is on the physical right. Paris
    # and 24 keep their internal order to its left. A long title elides
    # at the other end. Reversing the source string fails these checks.
    city, trip, mixed, long, dots = (ink[k] for k in ("City", "Trip", "Mixed", "Places", "Dots"))
    gap = (mixed.shape[1] - trip.shape[1] - city.shape[1]) / scale
    assert 0 <= gap <= 12 and long.shape[1] > mixed.shape[1], (case, gap)
    scores = {
        "city": edge_match(mixed, city, scale, True),
        "trip": edge_match(mixed, trip, scale, False),
        "prefix": edge_match(long, mixed, scale, True),
        "ellipsis": edge_match(long, dots, scale, False),
    }
    assert min(scores.values()) >= 0.78, (case, scores)
    return scores


def native(root, labels):
    results = {}
    for lang, names in labels.items():
        folder = root / lang
        rows = read(folder / "titles.json")
        assert [r["title"] for r in rows] == [names[key] for key in TITLES], folder
        ink, bounds = {}, {}
        for i, row in enumerate(rows):
            key = TITLES[i]
            assert row["rtl"], (folder, key)
            widths = CAPTIONS["check_admission"](row, [names[k] for k in ACTIONS], (lang, key))
            assert {360, 400, 540, 840} <= widths
            frame = pixels(folder / f"{i}-360.png")
            scale = frame.shape[1] / 360
            ink[key], bounds[key] = title_ink(frame, scale)
        results[lang] = dict(titles=bounds, similarity=check_order(ink, scale, folder))
    return results


def check_controls(state, names, title, target, platform):
    nodes = state["controls"]
    popup = target != "More"
    assert state.get("key", True)
    assert [n["label"] for n in nodes if n["focused"]] == [names[target]]
    # On Windows the open menu becomes a modal UIA subtree.
    titles = [n["label"] for n in nodes if n["role"] in ("AXStaticText", "text", "label", "static")]
    if not (popup and platform == "windows"):
        assert titles == [names[title]], titles
    items = [n for n in nodes if n["role"] in ("AXMenuItem", "menu item")]
    assert all(n["enabled"] == (n["label"] != names["Copy"]) for n in items)
    wanted = ["Nav", "Tools", "Add"] if popup else []
    child = target in ACTIONS
    if child or len(items) > len(wanted):  # A delayed preview may already be visible.
        wanted.extend(ACTIONS[:2] if target in ("Nav", "Previous", "Next") else ACTIONS[2:5])
    assert sorted(n["label"] for n in items) == sorted(names[k] for k in wanted)


def replay(folder, scale, labels, platform):
    states = read(folder / "tree.json")
    assert [s["step"] for s in states] == list(STEPS), folder
    commands = [s for s in (folder / "app.log").read_text(errors="replace").splitlines()
                if s.startswith("action ")]
    assert commands == ["action 360 Share", "action 360 Next"], (folder, commands)
    result, ink = {}, {}
    for state in states:
        step = state["step"]
        lang, key, target = STEPS[step]
        path = folder / f"{step}.png"
        try:
            check_controls(state, labels[lang], key, target, platform)
        except AssertionError as error:
            raise AssertionError((folder, step, error, state["controls"])) from error
        frame = pixels(path)[-round(280*scale):]
        assert frame.shape[:2] == (round(280*scale), round(360*scale)), (path, frame.shape)
        ink[step], bounds = title_ink(frame, scale)
        assert bounds[0] >= 113, (path, bounds)
        if key == "Places":
            assert bounds[0] < 138, (path, bounds)
        row = CAPTIONS["selection"](frame, scale)
        assert bool(row) == (target != "More"), (path, row)
        if row:
            left, right, y = row
            center = {"Nav": 64, "Tools": 88, "Pin": 88, "Share": 136, "Previous": 64, "Next": 88}
            assert abs(center[target] - y) <= 2, (path, row)
            if target in ACTIONS:
                assert 177 <= left <= 188 and 267 <= right <= 354, (path, row)
            else:
                assert 5 <= left <= 13 and 166 <= right <= 186, (path, row)
        result[step] = dict(title=bounds, row=row)

    assert result["share"] == result["ar-share"], folder
    scores = {}
    for lang in ("ar", "he"):
        samples = dict(zip(TITLES, (ink[k] for k in (
            f"{lang}-long", f"{lang}-city", "trip", f"{lang}-mixed", "dots"))))
        scores[lang] = check_order(samples, scale, (folder, lang))
    return dict(steps=result, similarity=scores)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", type=Path, default=ROOT/"swiftui")
    parser.add_argument("--record", action="store_true")
    platforms = ("mac", "windows", "linux")
    for key in platforms:
        parser.add_argument("--" + key, type=Path)
    args = parser.parse_args()
    labels = translations()
    results = {"swiftui": native(args.native, labels)}
    print("SwiftUI · 10 mirrored titles, admission at 388, 529 and 537 pt")
    paths = {k: getattr(args, k) for k in platforms if getattr(args, k)}
    for platform, folder in (paths or {k: ROOT/k for k in platforms}).items():
        if platform == "linux":
            cases = [(f"x11/{s}", s) for s in (1, 1.25, 1.5, 2)]
            cases += [(f"wayland/{t}/{s}", s) for t in ("light", "dark") for s in (1, 2)]
        else:
            cases = [(f"{t}/bidi", 1) for t in ("light", "dark")]
        results[platform] = {key: replay(folder/key, s, labels, platform) for key, s in cases}
        print(platform, len(STEPS)*len(cases), "title and menu observations")
    if not paths:
        path = ROOT / "results.json"
        if args.record:
            path.write_text(json.dumps(results, indent=2) + "\n")
        else:
            assert results == read(path), path


if __name__ == "__main__":
    main()
