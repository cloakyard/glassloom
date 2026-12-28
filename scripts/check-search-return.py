#!/usr/bin/env python3
"""Cross-check window contact receipts, XCTest state and browser focus on iPad."""
import argparse
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROOF = ROOT / "evidence/interaction/convergence/search-web/dismissal"
# Pause requested *after* the first injection returns. The device supplies
# the real interval. The last two taps are controls after the transition.
CASES = [(pause, x) for pause in (0, 65) for x in (531.5, 303.75, 670, 788)]
CASES += [(600, 303.75), (600, 788)]


def read_capture(folder):
    manifest = (folder / "SHA256SUMS").read_text().splitlines()
    versions = {line.split("  ")[1].split("/")[0] for line in manifest if line.endswith("/tab-search.mjs")}
    version, = versions
    result = {"package": version}
    for kind in ("NativeReturn", "WebReturn"):
        run = folder / kind
        log = (run / "run.log").read_text()
        assert "** TEST EXECUTE SUCCEEDED **" in log
        cases = [json.loads(line.removeprefix("Return probe ")) for line in log.splitlines()
                 if line.startswith("Return probe ")]
        receipts = run / "receipts"
        touches = sorted(json.loads(p.read_text()) for p in receipts.glob("*.json"))
        for row, edges in zip(cases, touches, strict=True):
            row["contacts"] = [[round((stamp - edges[0][0]) * 1000, 3),
                                round((received - edges[0][0]) * 1000, 3), x, y, phase]
                               for stamp, received, x, y, phase in edges]
        if kind == "WebReturn":
            events = sorted((json.loads(p.read_text()) for p in receipts.glob("*.web")),
                            key=lambda data: data["edges"][0][1])
            for row, page in zip(cases, events, strict=True):
                row["page"] = page
        result[kind] = cases
    return result


def check_row(row, case, web):
    pause, x = case
    assert (row["pauseMs"], row["x"]) == case
    points = row["contacts"]
    assert [r[4] for r in points] == [0, 3, 0, 3]
    for i, (stamp, observed, px, py, _) in enumerate(points):
        assert math.isfinite(stamp) and math.isfinite(observed)
        assert i == 0 or (points[i-1][0] < stamp and points[i-1][1] <= observed)
        assert abs(px - (246 if i < 2 else x)) <= .5 and py == (540 if i < 2 else 54)
    assert points[0][0] == 0
    for i in (0, 2):
        assert 60 <= points[i+1][0] - points[i][0] <= 75
    gap = points[2][0] - points[1][0]
    # Reject setup taps, missing contacts and waits for animation idle.
    assert 180 <= gap - pause <= 340, (case, gap)
    choices = [row[k] for k in ("first", "selected", "keyboard")]
    assert all(type(value) is bool for value in choices) and sum(choices) == 1
    state = ("tabs", "selected", "editing")[choices.index(True)]
    if web:
        page = row["page"]
        assert page["stage"] == state and page["tab"] == "guide"
        assert (page["focus"] == "coast-query") == row["keyboard"]
        assert page["renderer"] in ("WebGL 2", "WebGPU")
        edges = [edge for edge in page["edges"] if edge[0].startswith("pointer")]
        assert [e[0] for e in edges] == ["pointerdown", "pointerup"] * 2
        assert edges[0][4] == "CANVAS"
        for event, contact in zip(edges, points, strict=True):
            assert abs((event[1] - edges[0][1]) - contact[0]) < 5
            assert abs(event[2] - contact[2]) <= 1 and abs(event[3] - contact[3]) <= 1
    return state, gap


def grade(report):
    assert re.fullmatch(r"glassloom-[a-f0-9]{16}", report["package"])
    misses = []
    for case, native, web in zip(CASES, report["NativeReturn"], report["WebReturn"], strict=True):
        ref, a = check_row(native, case, False)
        actual, b = check_row(web, case, True)
        assert abs(a-b) < 65, (case, a, b)
        expected = "tabs" if case[1] == 303.75 else "editing" if case == (600, 788) else "selected"
        assert ref == expected, (case, "SwiftUI reference changed", ref)
        if ref != actual:
            misses.append((case, ref, actual))
    print(report["package"], len(CASES)-len(misses), "of", len(CASES), "matching outcomes", misses)
    return misses


def check_updates():
    before, after = (json.loads((PROOF / f"updates-{version}.json").read_text()) for version in ("before", "after"))
    totals = [0, 0]
    assert [run["engine"] for run in before["browsers"]] == ["chromium", "firefox", "webkit"]
    for old, new in zip(before["browsers"], after["browsers"], strict=True):
        assert (old["engine"], old["version"]) == (new["engine"], new["version"])
        for width in ("402", "820"):
            for hz in ("60", "120"):
                a, b = old["updates"][width][hz], new["updates"][width][hz]
                assert a["geometry"] == b["geometry"] and re.fullmatch("[a-f0-9]{64}", b["geometry"])
                assert b["sameStyle"] == b["sameTarget"] == 0
                assert 0 < b["targets"] < a["targets"] and 0 < b["styles"] < a["styles"]
                for i, row in enumerate((a, b)):
                    totals[i] += row["styles"] + row["targets"]
        for direction in ("ltr", "rtl"):
            actions = new["touch"][direction]
            for name in ("restore16", "restore290", "regrip290", "regrip355"):
                assert actions[name] == ["selected", "trips"]
            for name in ("regrip16", "regrip600"):
                assert actions[name] == ["editing", "trips"]
            assert actions["restore600"] == ["tabs", "trips"]
    print("12 geometry traces match. Style and hit-target calls", *totals)
    return before["package"], after["package"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, nargs="?")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run the checker with Python assertions enabled")
    if args.capture:
        report = read_capture(args.capture)
        assert not grade(report), "Search outcomes changed"
        if args.output:
            args.output.write_text(json.dumps(report, indent=2) + "\n")
    else:
        if args.output:
            parser.error("specify a capture folder with --output")
        before, after = (json.loads((PROOF / f"{name}.json").read_text()) for name in ("before", "after"))
        assert check_updates() == (before["package"], after["package"])
        failures = grade(before)
        assert failures == [((pause, x), "selected", state) for pause in (0, 65)
                            for x, state in [(531.5, "tabs"), (788, "editing")]]
        assert not grade(after)
