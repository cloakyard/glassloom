"""Time paired inspector CLI invocations using two locally saved native suites."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import statistics
import subprocess
import sys
import time


def run(baseline, left, right, pairs):
    scripts = {"before": baseline, "after": Path(__file__).resolve().parents[4] / "scripts/inspect-macos.py"}
    times = {key: [] for key in scripts}
    reference = None
    for index in range(pairs):
        for label in list(scripts)[::(1 if index % 2 == 0 else -1)]:
            start = time.perf_counter_ns()
            process = subprocess.run([sys.executable, scripts[label], "diff", "--against", left,
                                      "--report", right], capture_output=True)
            duration = time.perf_counter_ns() - start
            if process.returncode not in (0, 1):
                raise RuntimeError(process.stderr or process.stdout)
            current = (process.returncode, process.stdout)
            if reference is None:
                reference = current
            if reference != current:
                raise ValueError("Inspector output changed")
            times[label].append(round(duration / 1e6, 1))
    result = json.loads(reference[1])
    return dict(python=sys.version.split()[0], input_sha256=[sha256(p.read_bytes()).hexdigest() for p in (left, right)],
                cases=result["cases"], checkpoints=result["checkpoints"], entries=result["entries"],
                changed=result["changedCheckpoints"], times_ms=times,
                median_ms={key: round(statistics.median(samples), 2) for key, samples in times.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "left", "right"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--pairs", type=int, default=12)
    args = parser.parse_args()
    if args.pairs < 2 or args.pairs % 2:
        parser.error("Use an even number of pairs to balance order")
    print(json.dumps(run(args.baseline, args.left, args.right, args.pairs), indent=2))
