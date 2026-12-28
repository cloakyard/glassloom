"""Compare per-update CPU cost from two versions of the GPUI focus example."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import median
import subprocess

STUDY = Path(__file__).resolve().parents[1] / "evidence/performance/focus"
ORDER = ("before", "after", "after", "before") * 2
COUNTS = (1, 24, 256, 1000, 4096)
CASES = ("update", "effects", "release", "batch")


def parse(lines):
    assert lines[-1] == "focus lifecycle passed", "missing two-window and concurrent release checks"
    expected = [(windows, handles, case) for windows in (0, 2)
                for handles in COUNTS for case in CASES for _ in range(9)]
    groups = {}
    for key, line in zip(expected, lines[:-1], strict=True):
        windows, handles, case, steps, elapsed = line.split(",")
        assert (int(windows), int(handles), case) == key, "missing or reordered sample"
        assert int(steps) == (100 if case == "effects" and key[1] >= 1000 else 1000)
        assert int(elapsed) > 0
        groups.setdefault(key, []).append(int(elapsed) / int(steps))
    return {key: median(values) for key, values in groups.items()}


def capture(root, binaries):
    root.mkdir(parents=True, exist_ok=False)
    receipts = []
    for i, name in enumerate(ORDER):
        binary = binaries[name].resolve(strict=True)
        digest = hashlib.sha256(binary.read_bytes()).hexdigest()
        lines = subprocess.check_output([binary, "--measure"], text=True, timeout=45)
        parse(lines.splitlines())
        path = root / f"{i}-{name}.txt"
        path.write_text(lines)
        receipts.append(dict(file=path.name, binary=digest,
                             sha256=hashlib.sha256(lines.encode()).hexdigest()))
    (root / "captures.json").write_text(json.dumps(receipts, indent=2) + "\n")


def grade(root):
    captures = json.loads((root / "captures.json").read_text())
    builds, runs = {}, []
    for i, (name, record) in enumerate(zip(ORDER, captures, strict=True)):
        assert record["file"] == f"{i}-{name}.txt"
        digest = record["binary"]
        assert len(digest) == 64 and digest == builds.setdefault(name, digest)
        lines = (root / record["file"]).read_text()
        assert hashlib.sha256(lines.encode()).hexdigest() == record["sha256"]
        runs.append(parse(lines.splitlines()))
    assert builds["before"] != builds["after"]
    rows = []
    for key in runs[0]:
        before, after = ([r[key] for n, r in zip(ORDER, runs) if n == version]
                         for version in ("before", "after"))
        old, new = median(before), median(after)
        rows.append(dict(windows=key[0], handles=key[1], case=key[2],
                         before_ns=round(old, 2), after_ns=round(new, 2),
                         saved_pct=round(100 * (1 - new / old), 1),
                         faster_pairs=sum(a < b for b, a in zip(before, after))))
    return rows


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    if not __debug__:
        cli.error("Run without -O to verify the measurements")
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--capture", type=Path, nargs=2, metavar=("BEFORE", "AFTER"))
    group.add_argument("--check-recorded", action="store_true")
    cli.add_argument("--folder", type=Path, default=STUDY)
    args = cli.parse_args()
    if args.capture:
        capture(args.folder, dict(zip(("before", "after"), args.capture)))
    results = grade(args.folder)
    summary = args.folder / "results.json"
    if args.check_recorded:
        assert json.loads(summary.read_text()) == results, "focus timings changed"
    else:
        summary.write_text(json.dumps(results, indent=2) + "\n")
    print("Verified 8 launches, 40 cases per launch and 9 timed batches per case.")
