"""Compare the GPUI display link to two CAMetalDisplayLink preferences on the same build."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

from blit_study import measure as measure_scene
from frame_study import capture_case, environment, misses_latency, p95, timestamp
from paired_frames import check_focus, receipt


def sequence():
    cases = [(width, mode, hz) for width in (1920, 3840)
             for mode in ("independent", "shared") for hz in (60, 120)]
    for order, cells, links in (("forward", cases, (0, 1, 2)), ("reverse", reversed(cases), (2, 1, 0))):
        for width, mode, hz in cells:
            for link in links:
                yield f"{order}-{width}-{mode}-{hz}-{link}.json", order, width, mode, hz, link


def measure(trace, width, mode, hz, link):
    """Check the actual drawable source. Only first presentations count towards latency."""
    result = measure_scene(trace, width, mode, hz)
    assert not result["idle_submissions"], "Unexpected idle drawing"
    assert all("presented" in d for d in trace["drawables"]), "Missing presentation callback"
    metadata = trace.get("metal_link")
    if not link:
        assert "metal_link" not in trace, "Expected CVDisplayLink"
    else:
        assert isinstance(metadata, dict) and type(metadata.get("latency")) in (int, float)
        assert metadata["latency"] == link, "Different latency preference"
        assert all(type(metadata.get(k)) is int and metadata[k] > 0 for k in ("starts", "ticks"))
    seen, last, linked, fallback = {}, 0, 0, 0
    for row in trace["drawables"]:
        frame = -row["x"] / trace["scale"]
        fields = {"link_tick", "link_deadline", "link_target"}.intersection(row)
        if fields:
            assert link and len(fields) == 3, "Unexpected or incomplete drawable identity"
            tick = row["link_tick"]
            assert type(tick) is int and last < tick <= metadata["ticks"], "Unmatched Metal callback"
            assert timestamp(row["link_target"]) and timestamp(row["link_deadline"])
            assert row["link_target"] >= row["link_deadline"], "Invalid target presentation time"
            last = tick
        if frame <= 24:
            continue
        if fields:
            linked += 1
        elif link:
            fallback += 1
        if row["presented"] and (frame not in seen or seen[frame]["presented"] > row["presented"]):
            seen[frame] = row
    if link:
        assert linked, "No measured submission used the supplied drawable"
        errors = [abs(row["presented"]-row["link_target"]) for row in seen.values() if "link_tick" in row]
        assert errors, "No supplied drawable reached the display first"
        result.update(driver=metadata, supplied=linked, fallback=fallback, first_supplied=len(errors),
                      target_error_p95_ms=p95(errors))
    return result


def capture(root, binary):
    binary = binary.resolve(strict=True)
    digest = sha256(binary.read_bytes()).hexdigest()
    root.mkdir(parents=True, exist_ok=False)
    receipts = []
    for name, _, width, mode, hz, link in sequence():
        path = root/name
        print(f"Capturing {name}", flush=True)
        capture_case(path, binary, width, 24, mode, hz, link=link)
        check_focus(path)
        receipts.append(receipt(path, digest))
    assert sha256(binary.read_bytes()).hexdigest() == digest, "Changed probe"
    (root/"captures.json").write_text(json.dumps(receipts, indent=2)+"\n")


def verify(root):
    records = json.loads((root/"captures.json").read_text())
    digest = records[0]["probe_sha256"]
    assert len(digest) == 64 and bytes.fromhex(digest).hex() == digest
    runs, work, conditions = [], {}, None
    for record, (name, order, width, mode, hz, link) in zip(records, sequence(), strict=True):
        path = root/name
        assert record == receipt(path, digest), f"Changed probe, trace or order at {name}"
        trace = json.loads(path.read_text())
        if conditions is None:
            conditions = environment(trace)
        assert conditions == environment(trace), f"Changed environment in {name}"
        result = measure(trace, width, mode, hz, link)
        shape = (result["lenses"], result["copies"], result["pixels_per_draw"])
        assert work.setdefault((width, mode), shape) == shape, f"Changed workload in {name}"
        runs.append(dict(order=order, link=link, **result))
    return dict(conditions=conditions, probe_sha256=digest, warmup_updates=24, idle_ms=1000, runs=runs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    if not __debug__:
        parser.error("Run without -O to validate the study")
    parser.add_argument("root", type=Path)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--capture", type=Path, metavar="PROBE")
    action.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    if args.capture:
        capture(args.root, args.capture)
    report = verify(args.root)
    dest = args.root/"results.json"
    if args.check_recorded:
        assert json.loads(dest.read_text()) == report, "Recorded results differ"
    else:
        dest.write_text(json.dumps(report, indent=2)+"\n")
    for link in (0, 1, 2):
        for hz in (60, 120):
            group = [r for r in report["runs"] if r["link"] == link and r["target_hz"] == hz]
            latency = median(r["latency_p95_ms"] for r in group)
            print(f"Link {link} · {hz} Hz · median of p95 {latency:.3f} ms · "
                  f"{sum(r['presented'] for r in group)}/{120*len(group)} updates displayed · "
                  f"{sum(not misses_latency(r) for r in group)}/{len(group)} within p95 budget")


if __name__ == "__main__":
    main()
