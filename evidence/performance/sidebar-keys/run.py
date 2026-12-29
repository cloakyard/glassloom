"""Compare sidebar key handling and full list reconstruction with the earlier Rust model."""
import argparse
import csv
import io
from pathlib import Path
import shutil
from statistics import median
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SOURCE = Path("crates/glassloom/src/list.rs")
BEFORE = "6b78c47cf4b9b0e1c7d0e14266c580a9b2be1c59"


def capture(path, plain):
    if path.exists():
        raise SystemExit(f"Choose a new output file, {path} exists")
    with tempfile.TemporaryDirectory() as d:
        folder = Path(d)
        for name, source in [
            ("before", subprocess.check_output(["git", "show", f"{BEFORE}:{SOURCE}"], cwd=ROOT, text=True)),
            ("after", (ROOT / SOURCE).read_text()),
        ]:
            section = source[source.index("/// Host-owned selection"):source.index("type Change =")]
            (folder / f"{name}.rs").write_text(section)
        shutil.copyfile(HERE / "compare.rs", folder / "compare.rs")
        cfg = ["--cfg", "gpui_accesskit"] if plain else []
        subprocess.run(["rustc", "--edition=2024", "-O", *cfg, "compare.rs"], cwd=folder, check=True)
        data = subprocess.check_output([folder / "compare"], text=True)
    report(data)
    with path.open("x") as f:
        f.write(data)


def report(data):
    rows = list(csv.DictReader(io.StringIO(data)))
    assert len(rows) == 3 * 6 * 2 * 12
    print("checked", rows[0]["checked"], "handled", rows[0]["changed"])
    for size in (32, 512, 8192):
        for scope in ("dispatch", "rebuild"):
            for case in ("flat", "expanded", "parent", "hidden", "disclose", "pass"):
                samples = [r for r in rows if int(r["rows"]) == size and r["case"] == case and r["scope"] == scope]
                assert [int(r["round"]) for r in samples] == list(range(12))
                count = 32768 // size if scope == "rebuild" else max(65536 // size, 1024)
                pairs = []
                for row in samples:
                    assert int(row["count"]) == count and int(row["checked"]) == 204800
                    assert int(row["changed"]) == 88320
                    before, after = int(row["before_ns"]) / count, int(row["after_ns"]) / count
                    assert before > 0 and after > 0
                    pairs.append((before, after))
                a, b = map(median, zip(*pairs))
                print(f"{size:4} {scope:8} {case:8} {a:10.2f} → {b:10.2f} ns    {a/b:8.2f}× "
                      f"{sum(y < x for x, y in pairs):2}/12 faster")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, help="Save an independent comparison to an unused CSV")
    parser.add_argument("--plain", action="store_true", help="Exclude the extra AppKit projection arrays")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O to enable verification")
    if args.capture:
        capture(args.capture, args.plain)
    else:
        if args.plain:
            parser.error("--plain requires --capture")
        for prefix in ("", "plain-"):
            a, b = [(HERE / f"{prefix}{name}.csv").read_text() for name in ("timing", "repeat")]
            assert a != b
            print("With AppKit arrays" if not prefix else "Without AppKit arrays")
            report(a)
            report(b)
