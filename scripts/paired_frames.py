"""Capture and verify matched Metal studies, reversing both workload and build order."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from frame_study import environment


def paired_cases(cases):
    for order, cells, builds in [("forward", cases, ("before", "after")),
                                ("reverse", reversed(cases), ("after", "before"))]:
        for width, mode, hz in cells:
            for build in builds:
                name = f"{order}-{width}-{mode}-{hz}-{build}.json"
                yield name, order, width, mode, hz, build


def probe_hashes(probes):
    hashes = {build: sha256(path.read_bytes()).hexdigest() for build, path in probes.items()}
    if hashes["before"] == hashes["after"]:
        raise ValueError("The two release probes are identical")
    return hashes


def receipt(path, digest):
    # Read as text so a checkout with CRLF can also verify the archive.
    return dict(name=path.name, probe_sha256=digest, trace_sha256=sha256(path.read_text().encode()).hexdigest())


def check_receipts(root, sequence):
    receipts = json.loads((root / "captures.json").read_text())
    builds = {}
    for item, (name, *_, build) in zip(receipts, sequence(), strict=True):
        digest = item["probe_sha256"]
        builds.setdefault(build, digest)
        assert len(digest) == 64 and digest == builds[build], "Probe changed during capture"
        assert item == receipt(root / name, digest), f"Trace or launch order changed at {name}"
    assert builds["before"] != builds["after"], "The two release probes are identical"
    return builds


def verify_runs(root, sequence, measure):
    builds = check_receipts(root, sequence)
    runs, conditions, work, pixels = [], None, {}, {}
    for name, order, width, mode, hz, build in sequence():
        trace = json.loads((root / name).read_text())
        if conditions is None:
            conditions = environment(trace)
        assert conditions == environment(trace), f"Changed environment in {name}"
        row = measure(trace, width, mode, hz)
        counts = (row["lenses"], row["copies"])
        assert work.setdefault((width, mode), counts) == counts, f"Changed work per draw in {name}"
        cost = row["pixels_per_draw"]
        assert pixels.setdefault((build, width, mode), cost) == cost, f"Transfer size changed in {name}"
        runs.append(dict(order=order, build=build, **row))
    return dict(conditions=conditions, probes=builds, warmup_updates=24, idle_ms=1000, runs=runs)


def check_focus(path):
    # Leave the original trace in place for diagnosis. Do not continue
    # opening foreground windows once another application has taken focus.
    trace = json.loads(path.read_text())
    if not trace["key"] or not all(active for _, _, active in trace["updates"]):
        raise InterruptedError(f"Window lost focus during {path.name}. Stopped capture.")


def run_study(description, sequence, capture_run, verify, *, experiments=()):
    parser = argparse.ArgumentParser(description=description)
    if not __debug__:
        parser.error("Run without -O to validate the study")
    parser.add_argument("root", type=Path)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--capture", nargs=2, type=Path, metavar=("BEFORE", "AFTER"))
    action.add_argument("--check-recorded", action="store_true")
    if experiments:
        modes = parser.add_mutually_exclusive_group()
        for flag, capture, grader, help_text in experiments:
            modes.add_argument(flag, dest="study", action="store_const", const=(capture, grader), help=help_text)
    parser.set_defaults(study=(capture_run, verify))
    args = parser.parse_args()
    capture_run, verify = args.study
    if args.capture:
        probes = dict(zip(("before", "after"), (p.resolve(strict=True) for p in args.capture), strict=True))
        hashes = probe_hashes(probes)
        receipts = []
        args.root.mkdir(parents=True, exist_ok=False)
        for name, _, width, mode, hz, build in sequence():
            print(f"Capturing {name}", flush=True)
            capture_run(args.root / name, probes[build], width, mode, hz)
            check_focus(args.root / name)
            receipts.append(receipt(args.root / name, hashes[build]))
        assert hashes == probe_hashes(probes), "Probe changed during capture"
        (args.root / "captures.json").write_text(json.dumps(receipts, indent=2) + "\n")
    report = verify(args.root)
    dest = args.root / "results.json"
    if args.check_recorded:
        assert json.loads(dest.read_text()) == report
    else:
        dest.write_text(json.dumps(report, indent=2) + "\n")
    return report
