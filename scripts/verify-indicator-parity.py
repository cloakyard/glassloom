#!/usr/bin/env python3
"""Regrade desktop indicators and compare compact browser bars with the mobile SwiftUI fixtures."""
import argparse
import json
from pathlib import Path
import runpy
import sys

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent / "evidence/interaction"
PROOF = HERE.parent / "evidence/verification/indicators"
THEMES = ("light", "dark")


def read(path):
    return json.loads(path.read_bytes())


def desktop():
    # Keep the original per-platform gates on the source frames and value logs.
    indicators = runpy.run_path(str(HERE / "verify-indicators.py"))
    windows = runpy.run_path(str(HERE / "verify-windows-progress-groups.py"))
    ranges = runpy.run_path(str(HERE / "verify-ranges.py"))
    activity = runpy.run_path(str(HERE / "verify-activity.py"))
    timed = runpy.run_path(str(HERE / "verify-timed.py"))
    base = ROOT / "indicators"
    compact = base / "compact"
    assert indicators["compact_frames"](compact) == read(compact / "results.json")
    for study, folder in ((indicators, base), (activity, ROOT / "activity"), (timed, ROOT / "timed")):
        mac = folder / "active" if study is timed else folder
        assert study["verify"](mac) == read(mac / "results.json"), mac
        for theme in THEMES:
            linux = folder / "linux" / theme
            assert study["verify"](linux, theme) == read(linux / "results.json"), linux
    for theme in THEMES:
        folder = base / "windows" / theme
        assert windows["grade_indicators"](folder, theme) == read(folder / "results.json"), folder

    # The range scene independently reads a 0–100 gauge during keyboard and mouse edits.
    count = 0
    for platform, cases in (("windows", THEMES), ("x11", ranges["SCALES"])):
        for case in cases:
            folder = ROOT / "ranges" / platform / str(case)
            options = {"dark": case == "dark"} if platform == "windows" else {"x11_scale": case}
            result = ranges["verify"](folder, archived=True, **options)
            assert result == read(folder / "results.json"), folder
            count += result["observations"]
    print("Desktop · four styles, 12 values across 12 configurations, waiting, timer and restart")
    print(f"Linked capacity gauge · {count} observations during focus and value changes")


def rgb(value):
    return np.array(list(bytes.fromhex(value.removeprefix("#"))))


def image(path):
    with Image.open(path) as frame:
        return np.asarray(frame.convert("RGB"), dtype=np.int16)


def check_bar(tile, reference, width, rtl=False, tolerance=0):
    # 2× browser CSS pixels, 8 CSS pixels of background around the track.
    track = int(reference["trackWidth"])
    assert tile.shape == (40, (track+16)*2, 3), tile.shape
    if rtl:
        tile = tile[:, ::-1]
    fill = rgb(reference["fillSRGB"])
    empty = rgb(reference["trackSRGB"])
    backdrop = rgb(reference["backgroundSRGB"])
    assert np.max(abs(tile[0] - backdrop)) <= 2
    area = np.max(abs(tile - backdrop), axis=2) > 12
    rows, cols = np.nonzero(area)
    assert (rows.min(), rows.max(), cols.min(), cols.max()) == (16, 15+2*reference["height"], 16, 15+2*track)
    assert area[20, 16:16+2*track].all(), "gap in track"
    blue = tile[:, :, 2] - tile[:, :, 0] > 150
    actual = np.count_nonzero(blue[20]) / 2
    assert abs(actual - width) <= tolerance, (actual, width)
    boundary = 16 + int(2*actual)
    assert blue[20, 16:boundary].all() and not blue[20, boundary:].any(), "wrong direction or stale fill"
    # Ignore rounded ends, checking the entire remaining center stripe for color.
    for start, stop, color in ((16, boundary, fill), (boundary, 16+2*track, empty)):
        if stop > start:
            assert np.max(abs(tile[18:22, start+5:stop-5] - color)) <= 2
    return actual


STATES = {
    "quarter": .25, "forward": .25, "three-quarters": .75, "passive": .75,
    "return": .25, "empty": 0, "half": .5, "full": 1, "reverse": .25,
    "reset": 0, "rtl": .75, "resume": .5, "interrupted": 0,
}


def check_folder(folder, engine, samples):
    trace = read(folder / "trace.json")
    assert trace["wait"] == [-1, True]
    assert list(trace["samples"]) == list(STATES)
    assert trace["changes"] == [[v, [v,v], [v,v]] for v in (0,.25,.5,.75,1,.75,.5,.25,0)]
    initial = image(folder / "quarter.png")
    for name, level in STATES.items():
        row = trace["samples"][name]
        assert row["values"] == [[0, 4*level, 4, -1], [10, 10+8*level, 18, -1]], name
        assert row["edits"] == 0 and row["focus"] in ("", "change", "after"), name
        if name not in ("passive", "return"):
            assert row["focus"] == ("after" if name == "forward" else "change"), name
        if engine == "chromium":
            assert row["tree"] == [["Distance", "progressbar", 0, 4*level, 4, False],
                                   ["Fuel", "meter", 10, 10+8*level, 18, False]], name
        picture = image(folder / f"{name}.png")
        assert picture.shape == (72, 608, 3)
        if level == .25:
            assert np.array_equal(picture, initial), name
        for control, tile in (("ProgressView", picture[:40]), ("Gauge", picture[32:])):
            for platform in ("iOS", "iPadOS"):
                percent = 75 if level == .75 else 25
                target = samples[platform, percent][control]
                expected = target["width"] if level in (.25, .75) else level * target["trackWidth"]
                check_bar(tile, target, expected, name in ("rtl","resume","interrupted"))
    for platform in ("iOS", "iPadOS"):
        reference = samples[platform, 65]["ProgressView"]
        bar = image(folder / f'plain-{int(reference["trackWidth"])}.png')
        # The 65% iPhone target is 240.5 pt. Native and browser pixel grids can round oppositely.
        check_bar(bar, reference, reference["width"], tolerance=1)


def web(folder):
    samples = read(ROOT / "apple-27/catalog/indicators-all.json")
    for theme in THEMES:
        references = {(v["platform"], v["percent"]): v for v in samples if v["appearance"] == theme}
        assert len(references) == 6
        for engine in ("chromium", "firefox", "webkit"):
            check_folder(folder / engine / theme, engine, references)
    print("Web · 156 grouped readings, 12 plain progress bars and 26 Chromium AX snapshots")


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run without -O to enable grading.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web-only", action="store_true", help="Skip desktop archive replay")
    parser.add_argument("--web-dir", type=Path, default=PROOF / "web", help="New browser replay directory")
    args = parser.parse_args()
    if not args.web_only:
        desktop()
    web(args.web_dir)
