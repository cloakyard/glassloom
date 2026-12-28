#!/usr/bin/env python3
"""Recheck the paired adaptive label measurements without a browser."""
from itertools import product
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "evidence/verification/adaptive-motion"


def check(condition, context):
    if not condition:
        raise ValueError(context)


def verify(report, revised):
    runs = report["results"]
    matrix = list(product(["chromium", "webkit"], ["WebGPU", "WebGL 2"], [True, False]))
    check([(r["engine"], r["backend"], r["keyed"]) for r in runs] == matrix, "incomplete browser matrix")
    labels = below = pixels = failed = misses = 0
    minimum = 21
    for run in runs:
        stats = run["stats"]
        check("apple" in run["device"].lower(), run["device"])
        check(stats["paints"] == stats["probes"] == (6 if run["keyed"] else 7), stats)
        check(stats["clicks"] == 1 and stats["extra"] == 0 and stats["needed"] == 2, stats)
        check(stats["moves"] == 15 and 0 <= stats["misses"] <= 15, stats)
        misses += stats["misses"]
        steps = run["observations"]
        check([s["x"] for s in steps] == [0, 16, 40, 64, -12, -64], "wrong edge positions")
        for step in steps:
            check(len(step["counts"]) == 3, "missing material")
            x = step["x"]
            dark = x in (40, 64)
            for label in step["counts"]:
                check(label["tone"] == ("dark" if dark else "light"), label)
                check(label["ink"] == ("white" if dark or not revised else "black"), label)
                check(label["backing"] == ("light" if revised and abs(x) < 20 else None), label)
                check(1 <= label["minimum"] <= 21, label)
                check(0 <= label["failed"] <= label["samples"] and label["samples"] > 400, label)
                check((label["minimum"] < 4.5) == bool(label["failed"]), label)
                labels += 1
                pixels += label["samples"]
                below += bool(label["failed"])
                failed += label["failed"]
                minimum = min(minimum, label["minimum"])
    totals = labels, below, pixels, failed
    check(totals == tuple(report[k] for k in ("labels", "below", "samples", "failed")), totals)
    check((below, failed, misses) == ((0, 0, 0) if revised else (96, 60456, 88)), totals)
    check(pixels == 105192 and (not revised or minimum >= 10.411), minimum)
    print(report["version"], f"{below}/{labels} labels below 4.5, {failed}/{pixels} pixels, "
          f"{misses}/120 rapid Clear misses")


def main():
    before, after = [json.loads((ROOT / f"{name}.json").read_text()) for name in ("before", "after")]
    check(before["version"] != after["version"] and before["os"] == after["os"], "unpaired builds")
    verify(before, False)
    verify(after, True)
    package = ROOT.parent / "slider-web/package/adaptive-motion.json"
    verify(json.loads(package.read_text()), True)
    for a, b in zip(before["results"], after["results"]):
        check(a["version"] == b["version"] and a["device"] == b["device"], "browser changed")
        for old, new in zip(a["observations"], b["observations"]):
            check([c["samples"] for c in old["counts"]] == [c["samples"] for c in new["counts"]],
                  "glyph mask changed")


if __name__ == "__main__":
    main()
