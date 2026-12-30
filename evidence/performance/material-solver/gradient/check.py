"""Regrade paired adaptive history runs or capture with the shared Rust harness."""

import argparse
import csv
import io
from statistics import median
import subprocess
import tempfile
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import history

BASE = "128822e4d178b6044b8c20fa313f9b9edb1062b0"


def ramp():
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        (folder / "impl.rs").write_text(history.generate())
        (folder / "ramp.rs").write_bytes((HERE / "ramp.rs").read_bytes())
        exe = folder / "ramp"
        subprocess.run(["rustc", "--edition=2024", "-O", folder / "ramp.rs", "-o", exe], check=True)
        return subprocess.check_output([exe], text=True)


def grade(data):
    rows = list(csv.DictReader(io.StringIO(data)))
    assert len(rows) == 32 * 6
    for name in ("dark", "bright", "crossing", "near", "invalid", "byte"):
        group = [r for r in rows if r["case"] == name]
        assert [int(r["round"]) for r in group] == list(range(32))
        assert all(int(r["calls"]) == 2048 for r in group)
        a, b = [[int(r[k]) / 2048 for r in group] for k in ("before_ns", "after_ns")]
        assert min(a+b) > 0
        print(name, round(median(a), 1), round(median(b), 1),
              round(100 * (1-median(y/x for x, y in zip(a, b))), 1), sum(x > y for x, y in zip(a,b)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O to validate the saved pairs.")
    history.BASE = BASE
    if args.capture:
        ramps = ramp()
        grade(ramps)
        with args.capture.with_suffix(".ramp.csv").open("x") as out:
            out.write(ramps)
        data = history.capture()
        history.report(data)
        with args.capture.open("x") as out:
            out.write(data)
    else:
        runs = [(HERE / name).read_text() for name in ("paired.csv", "repeat.csv")]
        assert runs[0] != runs[1]
        for data in runs:
            history.report(data)
        for name in ("paired.ramp.csv", "repeat.ramp.csv"):
            grade((HERE / name).read_text())


if __name__ == "__main__":
    main()
