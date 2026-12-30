"""Compare Web Capture actions and frame handoffs with recorded Mac observations."""

import argparse
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "evidence/verification"
SAVED = ROOT / "status-web"


def native(name):
    rows = json.loads((ROOT / f"status-mac/{name}.json").read_text())
    return {row["step"]: row for row in rows}


def verify_panels(path, *, before=False):
    reference = native("panel")
    for step in ("cancel-panel", "close-panel", "deactivate-panel"):
        assert "window" not in reference[step]
    panel = reference["panel"]
    profiles = json.loads(path.read_text())["panels"]
    assert [(r["engine"], r["touch"]) for r in profiles] == [
        (engine, touch)
        for engine in ("chromium", "firefox", "webkit")
        for touch in (False, True)
    ]
    for r in profiles:
        touch = r["touch"]
        assert r["edits"] == "yy"
        gap = -44 if before and touch else 13
        assert r["standalone"] == dict(initial="next", animations=[], side="top", gap=gap)
        assert [case["action"] for case in r["cases"]] == ["escape", "leave", "reload", "toggle"]
        for i, case in enumerate(r["cases"]):
            assert case["initial"] == "next" and case["buttons"] == ["Next device", "Done"]
            assert all(button in panel for button in case["buttons"])
            x, y, w, h = case["panel"]
            assert [w, h] == panel["window"][2:]
            assert 8 <= x <= r["width"] - w - 8 and 8 <= y <= r["height"] - h - 8
            ax, ay, aw, ah = case["anchor"]
            assert aw == panel["status"][2] and ah == (44 if touch else panel["status"][3])
            assert ax == (r["width"] - aw - 10 if i % 2 else 10)
            assert ay == (r["height"] - ah - 10 if i >= 2 else 10)
            assert case["side"] == ("top" if i >= 2 else "bottom")
            assert (ay - y - h if i >= 2 else y - ay - ah) == gap
            assert case["animations"] == ([400] if touch and not before else [])
            assert case["open"] is (before and case["action"] != "toggle")
            assert case["returned"] is (not case["open"] and i in (0, 3))
    return sum(len(r["cases"]) for r in profiles)


def verify_editors(path, *, before=False):
    profiles = json.loads(path.read_text())["runs"]
    assert [(r["engine"], r["touch"]) for r in profiles] == [
        (engine, touch)
        for engine in ("chromium", "firefox", "webkit")
        for touch in (False, True)
    ]
    for r in profiles:
        assert r["width"] == (390 if r["touch"] else 500)
        assert r["outside"] == "yzyzyz"
        assert r["departures"] == [
            dict(mode=mode, stayed=before) for mode in ("direct", "wrapper", "navigate")
        ]
        if before:
            assert r["escape"][0] is False
        else:
            assert r["escape"] == [True, False, "more", "escape"]
            assert r["idle"] == r["returned"] == r["destroyed"] == 0
    return sum(len(r["departures"]) for r in profiles)


def verify_ownership(path, *, before=False):
    profiles = json.loads(path.read_text())["runs"]
    assert [(r["engine"], r["touch"]) for r in profiles] == [
        (engine, touch)
        for engine in ("chromium", "firefox", "webkit")
        for touch in (False, True)
    ]
    for r in profiles:
        assert r["width"] == (390 if r["touch"] else 500)
        if before:
            assert r["late"] == [True, True, ""]
            assert r["wrapper"] in ([True, False, "launch", "escape"], [False, True, ""])
        else:
            assert r["late"] == [True, False, "more", "escape"]
            assert r["wrapper"] == [True, False, "launch", "escape"]
    if before:
        assert sum(not r["wrapper"][0] for r in profiles) == 4
    return len(profiles) * 2


def verify_bridge(path, *, saved=False, guarded=True, compare_with=None):
    """Check the host/app/editor replay, including its negative controls."""
    report = json.loads(path.read_text())
    assert re.fullmatch("glassloom-[0-9a-f]{16}", report["module"])
    assert report["suspendCaption"] is guarded
    assert report["platform"] and report["release"] and report["input"]
    engines = ("chromium", "firefox", "webkit") if guarded else ("webkit",)
    runs = report["runs"]
    assert [(r["engine"], r["touch"], r["nested"]) for r in runs] == [
        (engine, touch, nested)
        for engine in engines for touch in (False, True) for nested in (False, True)
    ], f"{path} must include every input and editor placement exactly once"
    if compare_with:
        other = json.loads(compare_with.read_text())
        assert report["module"] == other["module"], "Compared replays used different builds"
        assert {(r["engine"], r["version"]) for r in runs} == {
            (r["engine"], r["version"]) for r in other["runs"] if r["engine"] in engines
        }, "Compared replays used different browsers"
    consumed = dict(trusted=True, consumed=True, offered=False)
    declined = dict(trusted=True, consumed=False, offered=False)
    for r in runs:
        assert r["version"] and r["width"] == (390 if r["touch"] else 500)
        assert r["disabledEscape"] == r["wrongOrigin"] == dict(keys=[consumed, declined], focus="iframe"), r
        assert r["enabledEscape"] == dict(
            keys=[consumed, dict(declined, offered=True)], focus="help" if r["nested"] else "opener"
        ), r
        assert r["staleIgnored"] is r["unrelatedIgnored"] is True, r
        assert r["sustainedOpen"] is False and r["outside"] == "ab" and r["actions"] == 0, r

        # The ordinary 100 ms check can catch a slow trip in CI. Only the
        # historical comparison requires all unassisted trips to be missed.
        raw, enabled = r["disabledBrief"], r["enabledBrief"]
        if saved:
            assert raw["open"] is True, r
            assert enabled["returned"] is (not guarded), r
        assert enabled["open"] is False and enabled["hiddenEdit"] is (not guarded), r
        for trip in (raw, enabled):
            assert isinstance(trip["open"], bool) and isinstance(trip["returned"], bool), r
            if trip["returned"]:
                assert math.isfinite(trip["ms"]) and trip["ms"] > 0, r
                retained = trip["open"] or (trip is enabled and not guarded)
                assert trip["focus"] == ("iframe" if retained else "opener"), r
            else:
                assert not trip["open"] and trip["ms"] is None and trip["focus"] == "outside", r
        assert enabled["outside"] == ("" if enabled["returned"] else "q"), r
    return len(runs)


def verify(path, *, before=False, package_only=False):
    menu = native("menu")
    panel = native("panel")
    lightbox = native("glassloom")
    report = json.loads(path.read_text())
    assert report["module"].startswith("glassloom-") and len(report["module"]) == 26
    hosts = ["package"] if before or package_only else ["package", "Lightbox"]
    runs = report["runs"]
    assert [(r["engine"], r["host"], r["touch"]) for r in runs] == [
        (engine, host, touch)
        for engine in ("chromium", "firefox", "webkit")
        for host in hosts
        for touch in (False, True)
    ]
    assert "menu" not in lightbox["deactivate-menu"]
    assert "window" not in panel["deactivate-panel"] and "window" not in panel["close-panel"]
    for r in runs:
        assert r["commands"] == menu["skip"]["commands"] == lightbox["skip"]["commands"]
        assert r["enabled"] == menu["skip"]["enabled"] == lightbox["skip"]["enabled"]
        assert [r["highlighted"]] == menu["skip"]["selected"] == lightbox["skip"]["selected"]
        assert r["buttons"] == ["Next device", "Done"]
        for button in r["buttons"]:
            assert button in panel["panel"] and button in lightbox["panel"]
        assert r["edits"] == "xx" and r["departures"] >= 2
        assert r["menuLeftOpen"] is before and r["panelLeftOpen"] is before
        if r["host"] == "package":
            assert r["panelAfterToggle"] is before
        if not before:
            assert r["imports"] == 1
        if r["touch"]:
            assert r["commandHeight"] >= 44
            assert len(r["panelHeights"]) == 2 and min(r["panelHeights"]) >= 44
    return len(runs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, help="Also check an extracted ZIP replay")
    parser.add_argument("--site", type=Path, help="Check all extracted ZIP and Lightbox site profiles")
    parser.add_argument("--bridge", type=Path, help="Also check a fresh test-panel-frames.mjs replay")
    args = parser.parse_args()
    before = verify(SAVED / "before.json", before=True)
    after = verify(SAVED / "results.json")
    print(f"Verified {before} previous failures and {after} passing browser runs.")
    edges = verify_panels(SAVED / "edges.json")
    assert verify_panels(SAVED / "edges-before.json", before=True) == edges
    print(f"Verified {edges} embedded panel placements before and after, plus top-level dismissal.")
    editors = verify_editors(SAVED / "editors.json")
    assert verify_editors(SAVED / "editors-before.json", before=True) == editors
    print(f"Verified {editors} cross-origin editor departures and nested Help dismissal before and after.")
    ownership = verify_ownership(SAVED / "ownership.json")
    assert verify_ownership(SAVED / "ownership-before.json", before=True) == ownership
    print(f"Verified {ownership} nested and late-mounted editor Escape checks.")
    bridge = SAVED / "bridge/results.json"
    paired = verify_bridge(bridge, saved=True)
    unguarded = verify_bridge(SAVED / "bridge/webkit-before.json", saved=True, guarded=False, compare_with=bridge)
    print(f"Verified {paired} paired frame bridge runs and {unguarded} unguarded WebKit edits.")
    if args.package:
        count = verify(args.package, package_only=True)
        verify_panels(args.package)
        print(f"Verified {count} ZIP runs against the Mac actions and {edges} edge placements.")
    if args.site:
        count = verify(args.site)
        placements = verify_panels(args.site)
        print(f"Verified {count} ZIP and Lightbox runs with {placements} embedded panel placements.")
    if args.bridge:
        count = verify_bridge(args.bridge, compare_with=args.package or args.site)
        print(f"Verified {count} fresh frame bridge runs with no hidden edits or unintended actions.")
