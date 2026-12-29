"""Collect and regrade paired results for the private GPUI path replay."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
CASES = ["fill", "stroke", "rim", "replay"]
BUILDS = ["before", "after"]


def measure(bin_dir):
    def output(program, *args):
        return subprocess.check_output([bin_dir / program, *args])

    dumps = [output(build, "validate") for build in BUILDS]
    assert dumps[0] == dumps[1], "Different shapes, masks, order, colors or replay"
    record = {
        "geometrySha256": hashlib.sha256(dumps[0]).hexdigest(),
        "allocations": {},
        "pairs": [],
    }
    for build in BUILDS:
        counts = output(build + "-count")
        assert counts == output(build + "-count"), "Unstable allocation count"
        record["allocations"][build] = {
            case: [int(calls), int(requested)]
            for case, calls, requested in (
                line.split() for line in counts.decode().splitlines()
            )
        }
    for build in BUILDS:
        output(build)
    for i in range(16):
        pair = {}
        for build in BUILDS if i % 2 == 0 else reversed(BUILDS):
            pair[build] = {
                case: float(ns)
                for case, ns in (
                    line.split() for line in output(build).decode().splitlines()
                )
            }
        record["pairs"].append(pair)
    return record


def report(record):
    assert len(record["pairs"]) == 16
    assert len(bytes.fromhex(record["geometrySha256"])) == 32
    result = {}
    for case in CASES:
        samples = [[pair[build][case] for pair in record["pairs"]] for build in BUILDS]
        assert all(0 < ns < 1e9 for seq in samples for ns in seq)
        times = list(map(median, samples))
        counts = [record["allocations"][build][case] for build in BUILDS]
        calls, requested = (
            [round(n / 240, 2) for n in col] for col in zip(*counts, strict=True)
        )
        assert 0 < calls[1] < calls[0] and 0 < requested[1] < requested[0]
        result[case] = {
            "medianNs": [round(t, 3) for t in times],
            "medianReductionPct": round(100 * (1 - times[1] / times[0]), 1),
            "fasterPairs": sum(a > b for a, b in zip(*samples, strict=True)),
            "callsPerFrame": calls,
            "requestedBytesPerFrame": requested,
        }
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--measure", type=Path, help="directory with both pairs of release binaries"
    )
    args = p.parse_args()
    if not __debug__:
        p.error("Assertions are required")
    if args.measure:
        data = measure(args.measure.resolve())
        data["summary"] = report(data)
        print(json.dumps(data, indent=2))
    else:
        data = json.loads((HERE / "results.json").read_text())
        assert report(data) == data["summary"]
        repeat = json.loads((HERE / "repeat.json").read_text())
        assert report(repeat) == repeat["summary"]
        for key in ("geometrySha256", "allocations"):
            assert data[key] == repeat[key], key
        print(json.dumps([data["summary"], repeat["summary"]], indent=2))
