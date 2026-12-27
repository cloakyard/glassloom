"""Check the archived upload workloads and summarize the two timing trials."""
from csv import DictReader
from pathlib import Path
from statistics import median
import json

HERE = Path(__file__).resolve().parent
CASES = {
    "triangle": (3, 1), "curve": (192, 1), "indicator": (288, 8),
    "toolbar": (2304, 24), "overlap": (2304, 1), "dense": (12288, 1),
}


def check(path):
    with path.open() as source:
        rows = list(DictReader(source))
    assert len(rows) == 12 * len(CASES)
    for label, (vertices, sprites) in CASES.items():
        runs = [row for row in rows if row["case"] == label]
        assert [int(row["round"]) for row in runs] == list(range(1, 13))
        reps = min(100_000, max(64, 1_500_000 // vertices))
        before, after, ratios = [], [], []
        for row in runs:
            assert int(row["vertex_bytes"]) == 104 * vertices
            assert int(row["sprite_bytes"]) == 16 * sprites
            assert int(row["repeats"]) == reps
            a, b = int(row["before_ns"]), int(row["after_ns"])
            assert a > 0 and b > 0
            before.append(a / reps)
            after.append(b / reps)
            ratios.append(a / b)
        print(f"{path.stem} {label} · {median(before):.1f} → {median(after):.1f} ns · "
              f"{median(ratios):.2f}× · {sum(r > 1 for r in ratios)}/12 faster")


if __name__ == "__main__":
    for take in ("first", "repeat"):
        check(HERE / (take + ".csv"))
    windows = json.loads((HERE / "windows.json").read_text())
    for name, count in (("paths", 4), ("shapes", 18)):
        for theme in ("light", "dark"):
            record = windows[name][theme]
            assert record["conditions"]["scale"] == 2 and record["conditions"]["keyWindow"]
            assert record["hits"] and len(record["rgbaSha256"]) == count
            assert all(len(bytes.fromhex(digest)) == 32 for digest in record["rgbaSha256"].values())
