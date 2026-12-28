"""Run the synthetic desktop text geometry comparison with rustc -O."""
import csv
import os
import subprocess
import sys
import tempfile
import tomllib
from collections import defaultdict
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def run():
    cargo = Path(os.environ.get("CARGO_HOME", Path.home() / ".cargo"))
    packages = tomllib.loads((ROOT / "Cargo.lock").read_text())["package"]
    version = next(p["version"] for p in packages if p["name"] == "unicode-segmentation")
    src = next(cargo.glob(f"registry/src/index.crates.io-*/unicode-segmentation-{version}/src/lib.rs"), None)
    if not src:
        raise SystemExit("Build the locked desktop crate once to populate Cargo's registry cache")
    with tempfile.TemporaryDirectory() as directory:
        lib = Path(directory) / "libunicode_segmentation.rlib"
        exe = Path(directory) / "compare"
        subprocess.run(["rustc", "-O", "--crate-name", "unicode_segmentation", "--crate-type",
                        "lib", "--edition", "2018", src, "-o", lib], cwd=ROOT, check=True)
        subprocess.run(["rustc", "-O", "--edition", "2024", "--extern", f"unicode_segmentation={lib}",
                        HERE / "compare.rs", "-o", exe], cwd=ROOT, check=True)
        return subprocess.check_output([exe], text=True)


def report(data):
    rows = defaultdict(list)
    for r in csv.DictReader(data.splitlines()):
        key = r["kind"], int(r["graphemes"]), int(r["visible"])
        rows[key].append((float(r["before_ns"]), float(r["after_ns"])))
    if len(rows) != 10 or any(len(pairs) != 10 for pairs in rows.values()):
        raise SystemExit("Expected ten pairs for each of ten cases")
    for key, pairs in rows.items():
        before, after = map(median, zip(*pairs))
        print(*key, f"{before:.2f} ns → {after:.2f} ns", f"{before/after:.2f}×",
              f"{sum(b < a for a, b in pairs)}/{len(pairs)} faster", file=sys.stderr)


if __name__ == "__main__":
    if sys.argv[1:] == ["--recorded"]:
        report((HERE / "timing.csv").read_text())
    elif not sys.argv[1:]:
        data = run()
        report(data)
        print(data, end="")
    else:
        raise SystemExit("Use --recorded or no arguments")
