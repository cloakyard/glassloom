"""Check the synthetic GPUI shaping reports. Run with paths or use the saved set."""
import csv
import math
import sys
from itertools import product
from pathlib import Path

SCRIPTS = ("latin", "combining", "greek", "cyrillic", "hebrew", "arabic", "devanagari",
           "japanese", "korean", "thai", "emoji", "unassigned")
SCALES = ("1", "1.25", "2")
WEIGHTS = ("regular", "emphasized")


def check(path):
    with path.open(newline="") as source:
        rows = list(csv.DictReader(source))
    widths = {}
    zeros = fallbacks = 0
    for row in rows:
        script, scale, weight = key = row["script"], row["scale"], row["weight"]
        width = float(row["width"])
        if (key in widths or not math.isfinite(width) or width <= 0
                or int(row["runs"]) < 1 or int(row["glyphs"]) < 1):
            raise ValueError(f"{path.name} invalid shape {key}")
        widths[key] = width
        if script == "unassigned":
            zeros += int(row["zero_ids"])
            continue
        if int(row["zero_ids"]) or (script == "emoji" and (row["glyphs"], row["emoji"]) != ("1", "1")):
            raise ValueError(f"{path.name} missing glyph or split emoji {key}")
        fallbacks += row["other_face"] == "true"
    if widths.keys() != set(product(SCRIPTS, SCALES, WEIGHTS)):
        raise ValueError(f"{path.name} unexpected corpus")
    for scale, weight in product(SCALES, WEIGHTS):
        if not math.isclose(widths["latin", scale, weight], widths["combining", scale, weight], abs_tol=.01):
            raise ValueError(f"{path.name} unequal canonical widths at {scale} {weight}")
    for script, weight in product(SCRIPTS[:-1], WEIGHTS):
        a, b, c = (widths[script, scale, weight] for scale in SCALES)
        if not a < b < c:
            raise ValueError(f"{path.name} width failed to grow for {script} {weight}")
    print(f"{path.name} · 66 samples · {fallbacks} used another face · {zeros} control glyph IDs were zero")


if __name__ == "__main__":
    paths = map(Path, sys.argv[1:]) if sys.argv[1:] else sorted(Path(__file__).parent.glob("*-glyphs.csv"))
    for path in paths:
        check(path)
