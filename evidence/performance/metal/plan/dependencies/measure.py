"""Measure the previous and revised glass planners on identical geometry."""
import argparse
import csv
from pathlib import Path
import shutil
from statistics import median
import subprocess
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
BEFORE = "defe3bf649ff2751afe9a6946f5ce1f1ac922eaf"


def capture(path):
    with TemporaryDirectory() as tmp:
        stage = Path(tmp)
        for folder in ("before", "after"):
            (stage / folder).mkdir()
            for name in ("glass_region.rs", "glass_sampling.rs"):
                dest = stage / folder / name
                if folder == "before":
                    dest.write_bytes(subprocess.check_output(
                        ["git", "show", f"{BEFORE}:patches/{name}"], cwd=ROOT
                    ))
                else:
                    shutil.copyfile(ROOT / "patches" / name, dest)
        shutil.copyfile(HERE / "bench.rs", stage / "bench.rs")
        subprocess.run(["rustc", "--edition=2024", "-O", "bench.rs", "-o", "bench"],
                       cwd=stage, check=True)
        data = subprocess.check_output([stage / "bench"])
        with path.open("xb") as out:
            out.write(data)


def report(path):
    with path.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    cases = [(1, "quarter")]
    for count in (3, 8, 11, 12, 16, 24, 32):
        cases.extend((count, m) for m in ("still", "last", "quarter", "pixel"))
    cases.extend((24, m) for m in (
        "vertical", "diagonal", "cross", "ordinary", "dense", "scatter", "stack", "column", "mixed"
    ))
    cases.append((32, "alternating"))
    assert len(rows) == 12 * len(cases)
    print("Lenses / motion · prior cache → revised cache · fresh · median paired saving")
    for count, motion in cases:
        selected = [r for r in rows if int(r["count"]) == count and r["motion"] == motion]
        assert [int(r["round"]) for r in selected] == list(range(3, 15))
        assert [int(r["first"]) for r in selected] == [0, 1, 2] * 4
        assert all(int(r["frames"]) == 4096 for r in selected)
        ns = [tuple(int(r[k]) / 4096 for k in ("old_ns", "new_ns", "fresh_ns")) for r in selected]
        assert all(min(group) > 0 for group in ns)
        old, new, fresh = map(median, zip(*ns))
        gain = median(100 * (1 - b/a) for a, b, _ in ns)
        print(f"{count:2} {motion:11} {old:7.1f} → {new:7.1f} · {fresh:7.1f} ns · "
              f"{gain:5.1f}% ({sum(b < a for a, b, _ in ns):2}/12)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--capture", action="store_true", help="Save a new timing file")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Do not disable assertions")
    if args.capture:
        capture(args.csv)
    report(args.csv)
