"""Measure only GlassPath point classification, excluding drawing and event routing."""

import argparse
import csv
import subprocess
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def capture(out):
    source = (ROOT / "crates/glassloom/src/drawing.rs").read_text()
    types = source[source.index("fn finite(") : source.index("impl GlassPath {")]
    contains = source[
        source.index("    pub fn contains") : source.index("\n}\n\n// Subdivide")
    ]
    assert contains.count("Some(p.y)") == 2
    baseline = contains.replace("pub fn contains", "fn baseline").replace(
        "Some(p.y)", "None"
    )
    flatten = source[
        source.index("fn flatten(") : source.index("/// Draw into a bounded parent")
    ]
    with TemporaryDirectory() as d:
        folder = Path(d)
        (folder / "methods.rs").write_text(
            types
            + "impl GlassPath {\n"
            + contains
            + "\n"
            + baseline
            + "\n}\n"
            + flatten
        )
        (folder / "compare.rs").write_text((HERE / "compare.rs").read_text())
        exe = folder / "compare"
        subprocess.run(
            ["rustc", "-O", "--edition", "2024", folder / "compare.rs", "-o", exe],
            cwd=ROOT,
            check=True,
        )
        data = subprocess.check_output([exe], text=True)
    with out.open("x") as file:
        file.write(data)


def check(path):
    with path.open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 36
    for shape in ("contour", "waves", "square"):
        samples = [row for row in rows if row["shape"] == shape]
        assert [int(r["round"]) for r in samples] == list(range(12))
        for row in samples:
            assert int(row["checked"]) == 139 * 163 * 4 and int(row["count"]) == 4096
            assert int(row["before_ns"]) > 0 and int(row["after_ns"]) > 0
        a, b = [
            median(int(row[k]) / 4096 for row in samples)
            for k in ("before_ns", "after_ns")
        ]
        print(f"{shape} {a:.1f} → {b:.1f} ns per hit, {a / b:.2f}×")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O to check the evidence")
    if args.capture:
        capture(args.capture)
        check(args.capture)
    else:
        for name in ["timing.csv", "repeat.csv"]:
            check(HERE / name)
