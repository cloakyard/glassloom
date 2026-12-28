"""Measure CPU gradient rasterization against the previous painter and regrade stored trials."""
import argparse
import csv
import math
from collections import defaultdict
from pathlib import Path
from statistics import median
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SOURCE = "crates/glassloom/src/gradient.rs"
BASE = "c51a30c86"
MANIFEST = """[package]
name = "glassloom-gradient-raster"
version = "0.0.0"
edition = "2024"
[dependencies]
image = { version = "=0.25.10", default-features = false }
[workspace]
"""


def implementation(source):
    return source[source.index("    fn paint_ramp("):source.index("    fn bytes(")]


def capture(path):
    old = subprocess.check_output(["git", "show", f"{BASE}:{SOURCE}"], cwd=ROOT, text=True)
    new = (ROOT / SOURCE).read_text()
    # Compile both painters against the same color math and image storage.
    shared = new[new.index("fn finite("):new.index("/// A fill for")]
    shared += new[new.index("// Oklab"):new.index("#[derive(PartialEq)]\nenum Fill")]
    code = shared + "impl Raster {\n"
    code += implementation(old).replace("fn paint_ramp(", "fn original(")
    code += implementation(new) + "}\n"
    template = (HERE / "measure.rs").read_text()
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        (base / "src").mkdir()
        (base / "Cargo.toml").write_text(MANIFEST)
        (base / "src/main.rs").write_text(template.replace("// PRODUCTION", code))
        result = subprocess.check_output([
            "cargo", "run", "--quiet", "--release", "--manifest-path", str(base / "Cargo.toml"),
            "--target-dir", str(base / "target"),
        ], cwd=ROOT, text=True)
    with path.open("x") as file:
        file.write(result)


def report(path):
    cases = defaultdict(list)
    with path.open() as file:
        for row in csv.DictReader(file):
            key = row["case"], int(row["width"]), int(row["height"])
            assert int(row["round"]) == len(cases[key]) + 1
            pair = float(row["old_ns"]), float(row["new_ns"])
            assert all(math.isfinite(value) and value > 0 for value in pair)
            cases[key].append(pair)
    assert set(cases) == {
        (name, w, h) for name in ("horizontal", "vertical", "diagonal", "radial", "angular")
        for w, h in ((160, 112), (320, 224), (1280, 720))
    }
    print(path.name)
    for (name, w, h), pairs in cases.items():
        assert len(pairs) == 12
        a, b = map(median, zip(*pairs))
        faster = sum(a > b for a, b in pairs)
        print(f"{name:10} {w}×{h} {a / 1000:.2f} → {b / 1000:.2f} µs {a / b:.2f}× {faster}/12 faster")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, help="Write a new CSV to an unused path")
    args = parser.parse_args()
    if args.capture:
        capture(args.capture)
        report(args.capture)
    else:
        for filename in ("first.csv", "repeat.csv"):
            report(HERE / filename)
