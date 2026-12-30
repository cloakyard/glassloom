"""Compare retained plans for full-row travel, partial edits and stationary rows."""
import argparse
import csv
import json
import os
from itertools import product
from pathlib import Path
import shutil
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BASELINE = "7cf524d622cfa4ff60a091fad101f3c1ed28db07"
BENCH = HERE.parent / "metal/plan/motion/bench.rs"
CASES = {(1, "quarter"), (32, "alternating")}
CASES.update(product((2, 3, 8, 24, 32),
                     ("still", "last", "quarter", "pixel", "untagged", "untagged-still", "lead", "pair", "ends")))
CASES.update((24, m) for m in ("vertical", "diagonal", "cross", "ordinary"))


def capture(dest, level):
    with TemporaryDirectory() as directory:
        base = Path(directory)
        for variant in ("before", "after"):
            (base / variant).mkdir()
            for filename in ("glass_region.rs", "glass_sampling.rs"):
                source = Path("patches") / filename
                if variant == "before":
                    content = subprocess.check_output(["git", "show", f"{BASELINE}:{source}"], cwd=ROOT)
                else:
                    content = (ROOT / source).read_bytes()
                (base / variant / filename).write_bytes(content)
        shutil.copyfile(BENCH, base / "bench.rs")
        subprocess.run(["rustc", "--edition=2024", f"-Copt-level={level}", "bench.rs"], cwd=base, check=True)
        csv_bytes = subprocess.check_output([base / ("bench.exe" if os.name == "nt" else "bench"), "--extended"])
        with dest.open("xb") as handle:
            handle.write(csv_bytes)


def compare(path):
    samples = {key: [] for key in CASES}
    with path.open(newline="") as f:
        for row in csv.DictReader(f):
            key = int(row["count"]), row["motion"]
            batch = int(row["round"])
            assert batch == len(samples[key]) + 3 and int(row["first"]) == batch % 3
            assert int(row["frames"]) == 4096
            costs = tuple(int(row[field]) / 4096 for field in ("old_ns", "new_ns", "fresh_ns"))
            assert min(costs) > 0
            samples[key].append(costs)
    assert all(len(v) == 12 for v in samples.values())
    print(path.parent.name, path.name, "previous, current, fresh ns per group")
    wins = 0
    for key, timings in sorted(samples.items()):
        old, new, fresh = map(median, zip(*timings))
        wins += new < old
        print(*key, round(old, 2), round(new, 2), round(fresh, 2))
    print(wins, "of", len(samples), "lower medians")


def windows(path):
    # The D3D11 probe supplies renderer draw records to the planner. Each
    # invocation already alternates fresh and cached planning within a pair.
    cases = ("1-fixed", "1-one", "8-fixed", "8-one", "8-all", "24-fixed", "24-one", "24-all")
    timings = {}
    with path.open(newline="") as stream:
        for row in csv.DictReader(stream):
            key = (int(row["opt_level"]), row["case"], row["build"], row["metric"], int(row["cycle"]))
            samples = [int(row[f"pair{i}"]) for i in range(1, 13)]
            assert key not in timings and min(samples) > 0
            timings[key] = samples
    assert set(timings) == set(product((1, 3), cases, ("before", "middle"),
                                       ("fresh_ns", "cached_ns"), range(1, 5)))
    for level, case in product((1, 3), cases):
        def cost(build):
            return median(v for i in range(1, 5)
                          for v in timings[level, case, build, "cached_ns", i])
        print("D3D11", level, case, cost("before"), cost("middle"))


def readbacks():
    def read(file):
        return json.loads(file.read_text())

    def work(folder):
        return {k: {n: v for n, v in row.items() if not n.endswith("_us")}
                for k, row in read(folder / "snapshots.json").items()}

    for driver, count, device in (("warp", 44, "Microsoft Basic Render Driver"),
                                  ("virtio", 6, "Red Hat VirtIO GPU 3D controller")):
        folder = HERE / "windows" / driver
        original = ROOT / "evidence/windows/arm64/plan" / driver
        log = (folder / "tests.txt").read_text()
        assert device in log and "aarch64" in log
        assert f"test result: ok. {count} passed; 0 failed;" in log
        hashes = read(folder / "sha256.json")
        assert len(hashes) == 40 and hashes == read(original / "sha256.json")
        assert len(work(folder)) == 15 and work(folder) == work(original)
        motion = read(folder / "results.json")
        assert motion == read(original / "results.json")
        print(driver, count, "tests and unchanged image hashes, schedules and motion results")


def offscreen():
    # These are separate captures. Compare the work and error measurements
    # exactly without treating GPU durations as reproducible.
    before, after = HERE / "reference", HERE / "offscreen"
    for file, count in (("circles", 156), ("margins", 41), ("clear-groups", 314), ("transfers", 8)):
        def records(folder):
            return json.loads((folder / f"{file}.json").read_text(),
                              object_hook=lambda row: {k: v for k, v in row.items() if k != "gpu_ms"})
        reference = records(before)
        assert len(reference) == count and reference == records(after)
        if file == "clear-groups":
            assert all(r["sequential_max"] == 0 and r["conservative_max"] <= 1 for r in reference.values())
    print("Matching Metal transfer schedules, margins and image errors")


def check_rejection():
    # Retain the entire first take, including the late presentation in the
    # baseline. The strict grader must continue to reject that window.
    sys.path.insert(0, str(ROOT))
    from evidence.performance.metal.travel import check as travel

    folder = HERE / "rejected"
    probes = travel.check_receipts(folder, travel.sequence)
    for series in ("live", "confirm"):
        assert probes == travel.check_receipts(HERE / series, travel.sequence)
    failed = []
    for name, _, width, _, hz, _ in travel.sequence():
        trace = json.loads((folder / name).read_text())
        try:
            travel.measure(trace, width, "travel", hz)
        except AssertionError as error:
            if not str(error).startswith("Stale scene 61 "):
                raise
            failed.append(name)
    assert failed == ["reverse-1920-independent-60-before.json"]
    print("Confirmed stale presentation in rejected baseline")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--level", choices=(1, 3), default=3, type=int)
    if not __debug__:
        parser.error("Run without -O to validate recorded work")
    args = parser.parse_args()
    if args.capture:
        capture(args.capture, args.level)
        compare(args.capture)
    else:
        for folder, level in product(("mac", "windows"), (1, 3)):
            compare(HERE / folder / f"bench-{level}.csv")
        for level in (1, 3):
            compare(HERE / "mac" / f"repeat-{level}.csv")
        windows(HERE / "windows/paired.csv")
        readbacks()
        offscreen()
        check_rejection()
