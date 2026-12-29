"""Check both captures or run a new paired measurement from the locked Unicode source."""
import argparse
import csv
import io
import os
from pathlib import Path
from statistics import median
import subprocess
import tempfile
import tomllib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
INPUTS = {"field": 4, "search": 16, "paragraph": 412, "notes": 65920,
          "single_line": 65280, "japanese": 7680, "token": 8192}
ACTIONS = ("next", "prev", "segment")


def capture(target):
    if target.exists():
        raise SystemExit(f"Choose an unused file for the capture. {target} already exists.")
    cargo = Path(os.environ.get("CARGO_HOME", Path.home() / ".cargo"))
    packages = tomllib.loads((ROOT / "Cargo.lock").read_text())["package"]
    version = next(p["version"] for p in packages if p["name"] == "unicode-segmentation")
    src = next(cargo.glob(f"registry/src/index.crates.io-*/unicode-segmentation-{version}/src/lib.rs"), None)
    if not src:
        raise SystemExit("Build the locked crate once to populate the Cargo registry cache")
    with tempfile.TemporaryDirectory() as directory:
        lib = Path(directory) / "libunicode_segmentation.rlib"
        exe = Path(directory) / "compare"
        subprocess.run(["rustc", "-O", "--crate-name", "unicode_segmentation", "--crate-type",
                        "lib", "--edition", "2018", src, "-o", lib], cwd=ROOT, check=True)
        subprocess.run(["rustc", "-O", "--edition", "2024", "--extern", f"unicode_segmentation={lib}",
                        HERE / "compare.rs", "-o", exe], cwd=ROOT, check=True)
        data = subprocess.check_output([exe], text=True)
    report(data)
    with target.open("x") as out:
        out.write(data)


def report(data):
    rows = list(csv.DictReader(io.StringIO(data)))
    assert len(rows) == len(INPUTS) * len(ACTIONS) * 12
    for name, size in INPUTS.items():
        positions = {"field": 5, "search": 16}.get(name, 67)
        count = max(3, 500000 // size // positions) * positions
        for action in ACTIONS:
            pairs = [r for r in rows if r["input"] == name and r["action"] == action]
            assert [int(r["round"]) for r in pairs] == list(range(12))
            samples = []
            for row in pairs:
                assert int(row["bytes"]) == size and int(row["count"]) == count
                assert int(row["checked"]) == 1962481
                a, b = int(row["before_ns"]) / count, int(row["after_ns"]) / count
                assert min(a, b) > 0
                samples.append((a, b))
            a, b = map(median, zip(*samples))
            print(f"{name:12} {size:5d} {action:8} {a:10.2f} → {b:10.2f} ns  "
                  f"{a/b:8.2f}×  {sum(a > b for a, b in samples):2}/12 faster")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    options = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O to check the evidence")
    if options.capture:
        capture(options.capture)
    else:
        a, b = [(HERE / name).read_text() for name in ("timing.csv", "repeat.csv")]
        assert a != b
        report(a)
        report(b)
