"""Compare keyboard navigation and range selection in two desktop table models."""
import argparse
import csv
import math
import shutil
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
MODEL = Path("crates/glassloom/src/table")
BASELINE = "a2bd12358"
MODES = ("arrows", "shift", "pages", "jump", "external")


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


def expected(size, mode):
    """Derive all 64 positions directly from the key sequences and stable IDs."""
    total = 0
    for i in range(64):
        if mode == "jump":
            position = (size - 1) * (i % 2)
        elif mode == "external":
            position = size // 2 + i * 997 % (size // 2) - 1
        else:
            steps_from_end = 8 - abs(7 - i % 16)
            position = size - 1 - steps_from_end * (3 if mode == "pages" else 1)
        row = (size - 1 - position) * 17 + 23
        selected = sum(range(23, row + 1, 17)) if mode == "shift" else row
        total += (i + 1) * (position + 3 * row + 7 * selected)
    return total


def grade(path):
    times = defaultdict(list)
    with path.open() as stream:
        for r in csv.DictReader(stream):
            mode, size = r["action"], int(r["rows"])
            assert size in (32, 8192, 65536) and mode in MODES
            pairs = times[size, mode]
            assert len(pairs) == int(r["batch"])
            assert int(r["iterations"]) == max(512, 8_388_608 // size)
            assert int(r["checked"]) == 64
            assert int(r["checksum"]) == expected(size, mode)
            pair = float(r["before_ns"]), float(r["after_ns"])
            assert all(math.isfinite(t) and t > 0 for t in pair)
            pairs.append(pair)
    assert list(times) == [(size, mode) for size in (32, 8192, 65536) for mode in MODES]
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
