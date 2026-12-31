#!/usr/bin/env python3
"""Check nested scroll ownership, glass images, keyboard anchors and touch routing."""
import argparse
from itertools import product
from pathlib import Path
import re
import runpy

from studio_capture import ROOT, load

HERE = ROOT / "scripts"
DATA = ROOT / "evidence"
STUDY = DATA / "interaction"
RIM = STUDY / "scroll-glass/regular-rim"
PROOF = DATA / "verification/scroll-parity"
THEMES = ("light", "dark")
origins = runpy.run_path(str(HERE / "review-scroll-origins.py"))
catalog = origins["catalog"]


def desktop():
    windows = runpy.run_path(str(HERE / "verify-windows-search-scroll.py"))
    wheel = windows["WHEEL"]
    glass = runpy.run_path(str(HERE / "verify-capsule-rim.py"))
    mac = wheel["mac"](RIM / "mac", False, False)
    assert mac == load(RIM / "mac/results.json")
    precision = {"mac": [], "linux": [], "windows": []}
    counts = dict.fromkeys(precision, 0)
    for axis, theme in product(("vertical", "horizontal"), THEMES):
        reference = mac[axis][theme]
        counts["mac"] += sum(row["compared"] for row in reference.values())
        precision["mac"].extend(reference["precise"]["regular_lens_error_srgb"].values())
        root = RIM / "linux" / axis / theme
        trial = wheel["linux"](root, axis, theme, RIM / "mac", False)
        assert trial == load(root / "results.json")
        counts["linux"] += sum(row["compared"] for row in trial.values())
        lenses = glass["nested"](RIM, axis, theme)
        assert lenses == load(RIM / "results.json")["nested"][axis][theme]
        for row in lenses["linux"].values():
            precision["linux"].extend(row.values())
        path = STUDY / "scroll-glass/windows" / axis / theme
        win = windows["scroll"](path, axis, theme)
        assert win == load(path / "results.json")
        assert win["positions_pt"] == reference["notches"]["swiftui"]
        counts["windows"] += win["steps"]
        precision["windows"].extend(win["regular_glass_error"].values())
    assert counts == {"mac": 284, "linux": 568, "windows": 68}
    for host, rows in precision.items():
        print(host, counts[host], "wheel events,", len(rows), "paired glass crops, peak interior and rim MAE",
              *(max(row[key] for row in rows) for key in ("interior", "rim")))
    # A coast stopped with a tap must not activate a selection or keep
    # moving. Windows additionally measures the thumb in the actual pixels.
    touch = runpy.run_path(str(ROOT / "ports/windows/touch_checks.py"))
    rows = touch["rows_touch"]
    touch["verify_collection"](DATA / "windows/arm64/desktop/contacts/rows",
                               list(rows.gestures(desktop=True)),
                               lambda stage, state, expected: rows.verify(stage, state, expected, windows=True))
    for client, source in (("wayland", "wayland"), ("xwayland", "x11")):
        records = load(STUDY / f"nested/linux/{source}-touch.json")["scales"]
        guest = load(STUDY / f"ubuntu-arm/{client}-nested.json")
        assert len(guest["samples"]) == 28
        assert all(row["samples"] == guest["samples"] for row in records.values())
        assert guest["samples"][16:20] == [
            ["momentum", [64, 88, 120], 0], ["edge tap", [64, 88, 120], 1],
            ["catch", [64, 48, 120], 1], ["fresh tap", [64, 48, 120], 2]]
    print("Ubuntu ARM and six Linux touch configurations agree on all 28 checkpoints")
    # A focus move before a scroll is not enough. Re-read the external
    # observer as the pane scrolls, shrinks, mirrors and tabs into view.
    preferences = runpy.run_path(str(HERE / "verify-preferences-focus.py"))
    for host in ("mac", "windows", "linux"):
        folder = preferences["ARCHIVE"] / host
        report = preferences["verify"](folder, host)
        assert report == load(folder / "results.json")
        for trace in (report.values() if host == "linux" else [report]):
            assert all(trace["focus"][k] == "Alert volume" for k in ("pane", "compact", "large", "short", "mirror"))
            assert trace["focus"]["first"] == trace["focus"]["return"] == preferences["SWITCH"]


def focus(rows):
    assert len(rows) == 12
    for axis, group, step, extent, start in (("vertical", rows[:6], 40, 300, 56),
                                             ("horizontal", rows[6:], 120, 528, 96)):
        back = "ArrowUp" if axis == "vertical" else "ArrowLeft"
        page = extent // step
        offset = 0
        for item, key, index in zip(group, ["Home", "PageDown", "End", back, "PageUp", "Home"],
                                    [1, 1+page, 48, 47, 47-page, 1], strict=True):
            assert item["orientation"] == axis and item["key"] == key
            assert item["index"] == index and item["name"] == f"Sample {index}"
            assert item["focus"] and 0 < item["mounted"] < item["total"] == 48
            # A nearest-anchor reveal moves just far enough to clear
            # the pinned controls, and leaves visible items where they are.
            offset = max(index*step-extent, min(offset, (index-1)*step))
            assert item["offset"] == offset
            assert item["start"] == start + (index-1)*step - offset
            assert item["end"] == item["start"] + step <= start + extent


def bars(report):
    assert set(report) == {"chromium", "firefox", "webkit"}
    for engine, record in report.items():
        for theme in THEMES:
            state = record[theme]
            assert state["states"] == 31 and state["dragCancelled"]
            assert (state["resizedStart"], state["centeredTop"]) == (80, 198)
            assert state["focus"]["drag"] == "Resize inspector"
            assert all(state["focus"][name] == "Details" for name in ("dismiss", "done", "close"))
            live = engine == "chromium" and theme == "light"
            assert state["renderer"].startswith("WebGPU" if live else "Opaque")
            if live:
                assert state["reduced"] == "Identical hidden, hard and soft frames, WebGPU restored"
            score = record["scores"][theme]
            assert score["rows_pt"] == dict(first=[56, 96], centered=[186, 226], last=[316, 356])
            assert score["inspector_widths_pt"] == {
                "inspect": 200, "drag": 240, "reopen": 280, "leading": 280, "rtl-drag": 228, "close": 0}
            focus(state["keyboard"])
    print("186 browser scroll frames and 72 keyboard reveals passed")


def outcome(native, web):
    assert native["before"] == web["before"] and native["after"] == web["after"]
    assert not web["earlyActions"]
    assert (native["scrollPt"] > 0) == (web["scroll"] > 0)
    if native["scrollPt"] == 0:
        assert web["scroll"] == 0
    if "events" in native:
        values = {"Off": ["Toggle", 0], "On": ["Toggle", 1],
                  "Near": ["Picker", 0], "Mid": ["Picker", 1], "Far": ["Picker", 2]}
        assert [values[e] for e in native["events"]] == web["changes"]


def touch(folder):
    versions = set()
    loads = []
    distances = []
    for study, case in (("origins", "testScrollOrigins"), ("distance", "testScrollDistance"),
                        ("tracking", "testScrollTracking")):
        path = folder / f"{study}.json"
        loads.append(load(path).get("load"))
        assert loads[-1] == loads[0], "Mixed input-load conditions"
        tracking = study == "tracking"
        catalog_path = STUDY / "apple-27/catalog" / ("scroll-tracking" if tracking else "scroll-origins")
        for device, theme in product(("iPhone", "iPad"), THEMES):
            suffix = "-distance" if study == "distance" else ""
            capture = load(catalog_path / f"{device}{suffix}.json")["modes"][theme]
            assert capture["tests"] == {case: "Passed"} and not capture["status"] and capture["matchingConditions"]
            conditions = capture["conditions"][case]
            assert conditions["os"].startswith("Version 27.") and conditions["appearance"] == theme
            native = capture["tracking"]
            if tracking:
                assert catalog["tracking_sequence"](native)
            else:
                assert catalog["origins_sequence"](native, distance=study == "distance")
            for row in native:
                for key in ("before", "after"):
                    match = re.fullmatch(r"Alerts ([01]), range ([012]), level (\d+)", row[key])
                    assert match
                    row[key] = list(map(int, match.groups()))
            trial = (origins["tracking"]["browser_run"](path, native) if tracking
                     else origins["web_run"](path, [native]))
            versions.add(trial["version"])
            for row, actual in zip(native, trial["rows"], strict=True):
                outcome(row, actual)
                if row["scrollPt"]:
                    distances.append(abs(row["scrollPt"] - actual["scroll"]))
    assert len(versions) == 1 and len(distances) == 24
    assert max(distances) <= 10, distances
    print(next(iter(versions)), "44 browser gestures vs 176 native outcomes. Maximum travel difference",
          max(distances))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without Python optimization so the comparisons are enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", type=Path, default=PROOF)
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--web-only", action="store_true")
    scope.add_argument("--touch-only", action="store_true", help="Compare tracking, origins and distance with SwiftUI")
    args = parser.parse_args()
    if not args.touch_only:
        bars(load(args.web / "scroll.json"))
    touch(args.web)
    if not (args.web_only or args.touch_only):
        desktop()
