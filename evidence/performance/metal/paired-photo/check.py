"""Compare the window, filtered display and drawable receipts on the same restart."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / "scripts"))
from frame_study import PHOTOS, capture_case, environment, p95
from paired_frames import check_focus, receipt
from presentation_trace import inspect, window_restart


def sequence():
    cases = [(photo, hz) for photo in PHOTOS for hz in (120, 60)]
    for order, rows in (("forward", cases), ("reverse", reversed(cases))):
        for photo, hz in rows:
            yield f"{order}-{photo}-{hz}.json", photo, hz


def resume_prefix(previous, digest):
    receipts = json.loads((previous/"captures.json").read_text())
    plan = list(sequence())
    if not len(plan)//2 <= len(receipts) < len(plan):
        raise ValueError("Resume requires a complete forward pass and an unfinished reverse pass")
    if any(r["probe_sha256"] != digest for r in receipts):
        raise ValueError("Resume with the identical release probe")
    verify(previous, interrupted_at=plan[len(receipts)][0])
    return receipts


def capture(root, binary, previous=None):
    binary = binary.resolve(strict=True)
    digest = sha256(binary.read_bytes()).hexdigest()
    receipts = resume_prefix(previous, digest) if previous else []
    root.mkdir(parents=True, exist_ok=False)
    for rec in receipts:
        copyfile(previous/rec["name"], root/rec["name"])
    if receipts:
        (root/"captures.json").write_text(json.dumps(receipts, indent=2)+"\n")
    for name, photo, hz in list(sequence())[len(receipts):]:
        print("Capturing", name, flush=True)
        path = root/name
        capture_case(path, binary, 1920, 24, "travel-shared", hz, wheel=True, layer="ordered",
                     restart_ms=3000, window_stream=True, display_stream=True, photo=photo)
        check_focus(path)
        receipts.append(receipt(path, digest))
        (root/"captures.json").write_text(json.dumps(receipts, indent=2)+"\n")
    assert sha256(binary.read_bytes()).hexdigest() == digest


def measure(trace, photo, hz, work):
    assert trace["case"] == dict(width=1920, count=24, mode="travel-shared", hz=hz)
    assert trace["photo"] == photo and trace["restart_ms"] == 3000
    assert trace["max_hz"] == 120 and trace["screen_width"] >= 1920 and trace["screen_height"] >= 1080
    frames = inspect(trace)
    gap = frames[72]["enqueued"] - frames[71]["handled"]
    assert 3000 <= gap < 3300 and trace["end"]-frames[-1]["handled"] >= 2490
    assert "queue_to_screen_ms" in frames[71] and "queue_to_screen_ms" in frames[-1]
    idle = 0
    for row in trace["drawables"]:
        assert row["limit"] == 3 and not row["transaction"]
        idle += row["encoded"] >= trace["end"] - 1000
        key = int(-row["x"]/2) % 16
        workload = row["lenses"], row["copies"], row["copied_pixels"]
        assert work.setdefault(key, workload) == workload
    shown = [f for f in frames[24:] if "queue_to_screen_ms" in f]
    missing = [f["step"] for f in frames[24:] if "queue_to_screen_ms" not in f]
    result = dict(photo=photo, hz=hz, restart_ms=round(gap, 3), shown=len(shown), missing=missing,
                  idle=idle, update_p95_ms=p95([f["queue_to_screen_ms"]-f["dispatch_ms"] for f in shown]))
    for source in ("window", "display"):
        result[source] = window_restart(trace, frames, source=source+"_samples")
    return result


def verify(root, *, interrupted_at=None):
    receipts = json.loads((root/"captures.json").read_text())
    plan = list(sequence())
    missing = []
    if interrupted_at is not None:
        # An interrupted recording may only contain the exact leading cases.
        # Never make a shortened capture look like a complete study.
        assert len(plan)//2 <= len(receipts) < len(plan)
        missing = [name for name, _, _ in plan[len(receipts):]]
        assert missing[0] == interrupted_at
        plan = plan[:len(receipts)]
    assert len(receipts) == len(plan), "Incomplete study"
    assert len({r["probe_sha256"] for r in receipts}) == 1
    assert len({r["trace_sha256"] for r in receipts}) == len(receipts)
    assert len(bytes.fromhex(receipts[0]["probe_sha256"])) == 32
    runs, work, settings = {}, {}, None
    for rec, (name, photo, hz) in zip(receipts, plan, strict=True):
        assert rec == receipt(root/name, rec["probe_sha256"])
        trace = json.loads((root/name).read_text())
        settings = settings or environment(trace)
        assert settings == environment(trace)
        runs[name] = measure(trace, photo, hz, work)
    assert len(work) == 16
    summary = {}
    for hz in (60, 120):
        group = [r for r in runs.values() if r["hz"] == hz]
        item = dict(shown=sum(r["shown"] for r in group),
                    idle=sum(r["idle"] for r in group), trials=len(group),
                    update_p95_ms=round(median(r["update_p95_ms"] for r in group), 3),
                    metal_ms=round(median(r["window"]["metal_ms"] for r in group), 3),
                    first_receipts=sum(73 not in r["missing"] for r in group))
        for source in ("window", "display"):
            item[source] = dict(first=sum(r[source]["sample_step"] == 73 for r in group),
                                median_ms=round(median(r[source]["sample_ms"] for r in group), 3))
        summary[str(hz)] = item
    return dict(settings=settings, uncaptured=missing, summary=summary, runs=runs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--capture", type=Path)
    mode.add_argument("--interrupted-at", help="Regrade a recorded prefix, naming the first missing trial")
    parser.add_argument("--resume-from", type=Path, help="Copy a verified first pass to a fresh capture directory")
    args = parser.parse_args()
    if args.resume_from and not args.capture:
        parser.error("--resume-from requires --capture")
    if not __debug__:
        parser.error("Run with assertions enabled")
    if args.capture:
        capture(args.root, args.capture, args.resume_from)
    result = verify(args.root, interrupted_at=args.interrupted_at)
    if args.capture:
        with (args.root/"results.json").open("x") as report:
            report.write(json.dumps(result, indent=2, allow_nan=False)+"\n")
    assert result == json.loads((args.root/"results.json").read_text())
    if result["uncaptured"]:
        print("Incomplete study. Missing:", ", ".join(result["uncaptured"]))
    print(json.dumps(result["summary"]))
