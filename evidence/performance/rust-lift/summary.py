"""Summarize the paired wall-clock samples saved by scripts/check-lift."""
import csv
from pathlib import Path
from statistics import median
import sys
from math import isfinite

path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("paired.csv")
with path.open() as source:
    rows = list(csv.DictReader(source))
if len(rows) != 48:
    raise ValueError("Expected twelve rounds for each of four movements")
for index, name in enumerate(("press", "release", "interruption", "catch")):
    samples = rows[index*12:index*12+12]
    before, after, speedups = [], [], []
    for number, sample in enumerate(samples, 1):
        order = "before" if number % 2 else "after"
        if (sample["phase"], int(sample["inputs"]), int(sample["round"]), sample["first"]) != (
                name, 3003 if index < 2 else 303303, number, order):
            raise ValueError(f"Unmatched comparison for {name} round {number}")
        a, b = float(sample["before_ns"]), float(sample["after_ns"])
        if not (isfinite(a) and isfinite(b) and a > 0 and b > 0):
            raise ValueError("Invalid duration")
        before.append(a)
        after.append(b)
        speedups.append(a/b)
    print(f"| {name.capitalize()} | {median(before):.2f} | {median(after):.2f} | "
          f"{median(speedups):.2f}× | {sum(r > 1 for r in speedups)}/12 |")
