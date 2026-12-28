"""Compare immediate and delayed relaunches of one ordered-input Metal probe."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
from time import monotonic_ns, sleep

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / "scripts"))
from frame_study import environment
from ordered_depth import measure
from paired_frames import check_focus, receipt


CASE = dict(width=1920, count=24, mode="independent", hz=120)
NS_PER_MS = 1_000_000


def sequence():
    yield "00-prime.json", None
    for i, arm in enumerate("ABBABAAB" * 2, 1):
        gap = 0 if arm == "A" else 1500
        yield f"{i:02}-{gap}ms.json", gap


def save(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n")


def capture(root, binary):
    binary = binary.resolve(strict=True)
    digest = sha256(binary.read_bytes()).hexdigest()
    root.mkdir(parents=True, exist_ok=False)
    env = {**os.environ, "GLASS_FRAME_PACING": "standard", "GLASS_FRAME_DRAWABLES": "3",
           "GLASS_FRAME_WHEEL": "1", "GLASS_FRAME_LINK": "0", "GLASS_FRAME_LAYER": "ordered"}
    receipts = []
    previous = None
    for name, gap in sequence():
        path = root / name
        print(f"Capturing {name}", flush=True)
        command = [binary, "--frame-study", path.resolve(), "1920", "24", "independent", "120"]
        if previous is not None:
            # Include verification and file I/O in the gap. Wait only for
            # the remainder. Bracket the blocking process call itself.
            remaining = previous + gap * NS_PER_MS - monotonic_ns()
            if remaining > 0:
                sleep(remaining / 1e9)
        start = monotonic_ns()
        subprocess.run(command, env=env, check=True, timeout=30)
        previous = monotonic_ns()
        trace = json.loads(path.read_text())
        if trace.get("interrupted"):
            raise InterruptedError(f"Interrupted capture at {name}")
        check_focus(path)
        trace["case"] = CASE
        path.write_text(json.dumps(trace, separators=(",", ":")) + "\n")
        receipts.append(dict(**receipt(path, digest), requested_ms=gap, start_ns=start, end_ns=previous))
    assert sha256(binary.read_bytes()).hexdigest() == digest, "Changed probe"
    save(root / "captures.json", receipts)


def summarize(rows):
    gaps = [r["elapsed_gap_ms"] for r in rows]
    movements = [r["first_queue_to_first_visible_ms"] for r in rows]
    return dict(launches=len(rows), min_gap_ms=min(gaps), max_gap_ms=max(gaps),
                first_shown=sum(r["first_visible_step"] == 1 for r in rows),
                first_missing=sum(1 in r["warmup_missing_updates"] for r in rows),
                invalid_order=sum(not r["order_valid"] for r in rows),
                first_change_median_ms=median(movements) if None not in movements else None,
                missing_warmups=sum(r["warmup_missing"] for r in rows),
                missing_measured=sum(len(r["missing_updates"]) for r in rows),
                complete_measured=sum(r["delivery_complete"] for r in rows),
                within_budget=sum(r["within_budget"] for r in rows))


def verify(root):
    records = json.loads((root / "captures.json").read_text())
    assert records, "No launch receipts"
    digest = records[0]["probe_sha256"]
    assert len(digest) == 64 and bytes.fromhex(digest).hex() == digest
    previous = conditions = work = None
    runs = []
    for record, (name, gap) in zip(records, sequence(), strict=True):
        path = root / name
        start, end = record["start_ns"], record["end_ns"]
        assert type(start) is type(end) is int and 0 <= start < end, "Invalid launch clock"
        assert record == dict(**receipt(path, digest), requested_ms=gap, start_ns=start, end_ns=end), \
            f"Changed trace, probe or launch order at {name}"
        elapsed = None if previous is None else start - previous
        if elapsed is not None:
            assert elapsed >= gap * NS_PER_MS, f"Shortened or overlapping launch at {name}"
            assert gap or elapsed < 1500 * NS_PER_MS, f"Immediate launch delayed into long arm at {name}"
        previous = end
        trace = json.loads(path.read_text())
        assert end - start >= trace["end"] * NS_PER_MS, "Trace exceeds process lifetime"
        if conditions is None:
            conditions = environment(trace)
        assert conditions == environment(trace), f"Changed environment at {name}"
        row = measure(trace, 1920, "independent", 120, 3, fixed=True)
        shape = row["lenses"], row["copies"], row["pixels_per_draw"]
        if work is None:
            work = shape
        assert work == shape, f"Changed workload at {name}"
        runs.append(dict(name=name, requested_ms=gap, process_ms=(end-start)/NS_PER_MS,
                         elapsed_gap_ms=None if elapsed is None else elapsed/NS_PER_MS, **row))
    prime, *measured = runs
    groups = [dict(requested_ms=gap, **summarize([r for r in measured if r["requested_ms"] == gap]))
              for gap in (0, 1500)]
    return dict(conditions=conditions, probe_sha256=digest, prime=prime, groups=groups, runs=measured)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--capture", type=Path, metavar="PROBE")
    action.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O to verify captures")
    if args.capture:
        capture(args.root, args.capture)
    report = verify(args.root)
    path = args.root / "results.json"
    if args.check_recorded:
        assert json.loads(path.read_text()) == report, "Recorded results differ"
    else:
        save(path, report)
    for g in report["groups"]:
        print(f"{g['requested_ms']} ms requested · {g['min_gap_ms']:.2f}–{g['max_gap_ms']:.2f} ms observed · "
              f"first shown {g['first_shown']}/{g['launches']} · "
              f"complete after warmup {g['complete_measured']}/{g['launches']} · "
              f"within budget {g['within_budget']}/{g['launches']}")


if __name__ == "__main__":
    main()
