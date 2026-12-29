"""Compare grouped moves in two desktop table models."""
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
BASELINE = "9bea5f7ac"


def capture(output):
    if output.exists():
        raise SystemExit(f"Choose a new CSV path, {output} exists")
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


def grade(path):
    times = defaultdict(list)
    cases = [(1, True, False, False), (2, False, False, False), (2, True, False, False),
             (8, True, False, False), (2, True, True, False), (2, True, True, True)]
    with path.open() as stream:
        for row in csv.DictReader(stream):
            n = int(row["rows"])
            assert n in (32, 8192, 65536)
            assert int(row["iterations"]) == max(32, 1_048_576 // n)
            assert int(row["checked"]) == 32
            flags = {"true": True, "false": False}
            key = (n, int(row["count"]), flags[row["retain"]], flags[row["scattered"]], flags[row["reverse"]])
            pairs = times[key]
            assert len(pairs) == int(row["batch"])
            pair = float(row["before_ns"]), float(row["after_ns"])
            assert all(math.isfinite(t) and t > 0 for t in pair)
            pairs.append(pair)
    assert list(times) == [(n, *c) for n in (32, 8192, 65536) for c in cases]
    for (n, count, retain, scattered, reverse), pairs in times.items():
        assert len(pairs) == 12
        a, b = map(median, zip(*pairs))
        wins = sum(x > y for x, y in pairs)
        kind = "reversed" if reverse else "gather" if scattered else "retained" if retain else "unique"
        print(f"{n:5} {count} {kind:8}  {a:10.1f} → {b:10.1f} ns   {a/b:.2f}×   {wins}/12 faster")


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
