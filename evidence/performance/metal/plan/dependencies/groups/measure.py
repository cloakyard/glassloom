"""Capture or regrade the paired alternating-batch planner benchmark."""
import argparse
import csv
from pathlib import Path
import shutil
from statistics import median
import subprocess
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[5]
BEFORE = "60fbec27ea6c865c7043775b4ce3124fd0ace480"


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
        shutil.copyfile(HERE / "batches.rs", stage / "batches.rs")
        subprocess.run(["rustc", "--edition=2024", "-O", "batches.rs", "-o", "bench"],
                       cwd=stage, check=True)
        data = subprocess.check_output([stage / "bench"])
        with path.open("xb") as out:
            out.write(data)


def report(path, sizes_to_check=("3+8", "8+24", "8+32", "24+32", "3+8+24", "8+8")):
    with path.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == len(sizes_to_check) * 5 * 12
    print("Order · motion · prior → revised (ns/group) · paired saving · faster rounds")
    for sizes in sizes_to_check:
        for motion in ("still", "first", "one", "all", "resize"):
            batch = [r for r in rows if r["sizes"] == sizes and r["motion"] == motion]
            assert [int(r["round"]) for r in batch] == list(range(2, 14))
            assert all(int(r["calls"]) == 3072 for r in batch)
            times = [tuple(int(r[k]) / 3072 for k in ("before_ns", "after_ns")) for r in batch]
            assert all(min(pair) > 0 for pair in times)
            old, new = map(median, zip(*times))
            gain = median(100 * (1 - b/a) for a, b in times)
            print(f"{sizes:6} {motion:6} {old:7.1f} → {new:7.1f} · "
                  f"{gain:6.1f}% ({sum(b < a for a, b in times):2}/12)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--capture", action="store_true", help="Write a new timing file")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Do not disable assertions")
    if args.capture:
        capture(args.csv)
    report(args.csv)
