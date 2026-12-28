"""Recompute paired planner costs. Check static groups, one moving lens and whole-group motion."""
import csv
from pathlib import Path
from statistics import median
import sys


def report(path):
    with open(path, newline="") as stream:
        records = list(csv.DictReader(stream))
    assert len(records) == 168
    for count in (1, 3, 8, 24, 32):
        for moving in ("none", "last", "all"):
            if count == 1 and moving == "all":
                continue
            rows = [r for r in records if r["count"] == str(count) and r["moving"] == moving]
            assert [int(r["round"]) for r in rows] == list(range(2, 14))
            assert [r["first"] for r in rows] == ["fresh", "reuse"]*6
            assert all(int(r["frames"]) == 4096 for r in rows)
            pairs = [(int(r["fresh_ns"])/4096, int(r["reuse_ns"])/4096) for r in rows]
            assert all(a > 0 and b > 0 for a, b in pairs)
            fresh, reuse = map(median, zip(*pairs))
            print(f"{count:2} moving={moving:5} {fresh:7.1f} → {reuse:7.1f} ns per plan · "
                  f"{median(100*(a-b)/a for a, b in pairs):5.1f}% saved · "
                  f"{sum(b<a for a,b in pairs)}/12 faster")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to verify the samples")
    report(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("paired.csv"))
