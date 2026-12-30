"""Recheck the paired public API samples. Durations are observations, not gates."""

import csv
import math
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent


def samples(name):
    with (HERE / f"{name}.csv").open() as stream:
        rows = list(csv.reader(stream))
    assert rows[0] == ["groups", "rows", "case", "allocations", "bytes", "iterations",
                       *(f"run_{i}_ns" for i in range(1, 6))]
    result = {}
    for groups, count, case, allocations, size, repeats, *ns in rows[1:]:
        key = (int(groups), int(count), case)
        assert key not in result
        assert int(repeats) == 400_000 // (1 + max(1, key[0]) * key[1])
        assert int(allocations) >= 0 and int(size) >= 0
        times = list(map(float, ns))
        assert len(times) == 5 and all(math.isfinite(t) and t > 0 for t in times)
        result[key] = int(allocations), int(size), median(times)
    return result


def main():
    before, after = samples("before"), samples("after")
    assert len(before) == len(after) == 12
    for groups, rows in ((0, 3), (0, 64), (8, 8), (16, 32)):
        for case in ("clone", "append", "construct"):
            key = groups, rows, case
            old, new = before[key], after[key]
            if case == "clone":
                assert old[0] == groups + 1 and old[1] > 0
                assert new[:2] == (0, 0)
            elif case == "append":
                assert new[0] == 2 and new[1] < old[1]
            else:
                assert new[0] == old[0] + groups + 1
                assert old[1] and new[1]
            print(f"{groups} groups, {rows} rows, {case}: {old[2]:.2f} → {new[2]:.2f} ns")


if __name__ == "__main__":
    main()
