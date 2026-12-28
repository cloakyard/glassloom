"""Compare display orders in the desktop table models before and after key extraction."""
import argparse
import csv
import math
import shutil
import subprocess
import tempfile
from collections import defaultdict
from functools import cache
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
MODEL = Path("crates/glassloom/src/table")
BASELINE = "05329b308"
MODES = ("number", "text", "ordered", "nested", "disclose", "folder", "cache")


def capture(output):
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        shutil.copyfile(HERE / "compare.rs", work / "compare.rs")
        for build in ("before", "after"):
            (work / "table" / build).mkdir(parents=True)
            for src, dest in (("model.rs", build + ".rs"), ("model/reorder.rs", build + "/reorder.rs")):
                path = MODEL / src
                code = (subprocess.check_output(["git", "show", f"{BASELINE}:{path}"], cwd=ROOT)
                        if build == "before" else (ROOT / path).read_bytes())
                (work / "table" / dest).write_bytes(code)
        subprocess.run(["rustc", "--edition", "2024", "-O", "compare.rs"], cwd=work, check=True)
        data = subprocess.check_output([work / "compare"], text=True)
    with output.open("x") as out:
        out.write(data)


@cache
def expected(size, mode, second):
    """Check the saved order summaries against a separate stable sort."""
    def key(row):
        rank = row * 2_654_435_761 % 65_537
        if mode == "text":
            return f"Édition {rank % 191}"
        return row if mode == "ordered" else rank

    def order(rows):
        if mode == "disclose":
            return rows
        if mode == "text":
            missing = [i for i in rows if i % 11 == 0]
            rows = [i for i in rows if i % 11 != 0]
        else:
            missing = []
        descending = second and mode not in ("cache", "folder")
        return sorted(rows, key=key, reverse=descending) + missing

    stride = 8 if mode in ("nested", "disclose", "folder") else 1
    ids = []
    for root in order(range(0, size, stride)):
        ids.append(root)
        closed = second and (mode == "disclose" or (mode == "folder" and root == size // 2))
        if stride == 8 and not closed:
            ids.extend(order(range(root + 1, root + stride)))
    return sum((pos + 1) * (row + 1) for pos, row in enumerate(ids))


def grade(path):
    times = defaultdict(list)
    with path.open() as stream:
        for r in csv.DictReader(stream):
            mode, size = r["action"], int(r["rows"])
            assert size in (32, 512, 8192) and mode in MODES
            assert int(r["first_order"]) == expected(size, mode, False)
            assert int(r["next_order"]) == expected(size, mode, True)
            pairs = times[size, mode]
            assert len(pairs) == int(r["batch"])
            assert int(r["iterations"]) == (100_000 if mode == "cache" else max(4, 16_384 // size))
            pair = float(r["before_ns"]), float(r["after_ns"])
            assert all(math.isfinite(t) and t > 0 for t in pair)
            pairs.append(pair)
    assert list(times) == [(size, mode) for size in (32, 512, 8192) for mode in MODES]
    for (size, mode), pairs in times.items():
        assert len(pairs) == 12
        a, b = map(median, zip(*pairs))
        wins = sum(x > y for x, y in pairs)
        print(f"{size:4} {mode:9}  {a:10.1f} → {b:10.1f} ns   {a/b:.2f}×   {wins}/12 faster")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, metavar="NEW_CSV")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run with assertions enabled")
    if args.capture:
        capture(args.capture)
        grade(args.capture)
    else:
        for name in ("timing.csv", "repeat.csv"):
            grade(HERE / name)
