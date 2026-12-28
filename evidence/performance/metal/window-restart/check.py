"""Match the first visible change in a paused window with the Metal presentation log."""
from base64 import b64decode
import json
import math
from pathlib import Path
import runpy
from statistics import median
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / "scripts"))
from frame_study import environment
from paired_frames import check_receipts, paired_cases, run_study

# Reuse the 72-event lead-in and the original grade at fixed depth. Only
# the second executable requests a stream. Neither may shorten the queue.
study = runpy.run_path(str(HERE.parent / "gesture-depth/check.py"))


def sequence():
    return paired_cases([(w, m + "-to-120", 120) for w in (1920, 3840)
                         for m in ("independent", "shared")])


def first_change(samples, start):
    # Relative motion is local to the hold. WindowServer may scale the
    # window slightly, so don't infer an absolute step from cumulative travel.
    pixels, stamps = [], []
    for t, arrival, data in samples:
        assert math.isfinite(t) and math.isfinite(arrival) and t <= arrival
        assert not stamps or stamps[-1] < t
        row = b64decode(data, validate=True)
        assert len(row) == 704
        stamps.append(t)
        pixels.append(row)
    held = [i for i, t in enumerate(stamps) if start - 220 < t < start]
    assert len(held) >= 8 and stamps[held[-1]] >= start - 25
    reference = pixels[held[-1]]
    assert all(pixels[i] == reference for i in held)
    i = next((i for i in range(held[-1]+1, len(pixels)) if pixels[i] != reference), None)
    assert i is not None, "No change observed after restart"
    base = np.frombuffer(reference, np.uint8).astype(np.int16)
    moved = np.frombuffer(pixels[i], np.uint8)[:688]
    candidates = np.lib.stride_tricks.sliding_window_view(base, len(moved))
    error = np.abs(candidates - moved).sum(axis=1)
    best, second = np.argsort(error)[:2]
    assert error[second] and error[best] * 3 < error[second], "Ambiguous displacement"
    return dict(held=len(held), index=i, offset_px=int(best), error=int(error[best]),
                second_error=int(error[second]), pts_ms=round(stamps[i] - start, 3),
                arrival_ms=round(samples[i][1] - start, 3))


def verify(root):
    probes = check_receipts(root, sequence)
    runs, work, settings = [], {}, None
    for name, order, width, mode, hz, build in sequence():
        trace = json.loads((root / name).read_text())
        if settings is None:
            settings = environment(trace)
        assert environment(trace) == settings
        row = study["measure"](trace, width, mode, hz, "before", work)
        assert row.pop("build") == "before" and not row["switched"]
        assert "resume" in row and "initial" in row, "Presentation order is invalid"
        streamed = build == "after"
        assert streamed == ("window_samples" in trace)
        entry = dict(order=order, stream=streamed, **row)
        queued = dict(trace["wheel_queued"])
        entry["gap_ms"] = round(queued[73] - trace["updates"][71][1], 3)
        entry["step73"] = [dict(encoded=round(r["encoded"]-queued[73], 3),
                                 gpu_end=round(r["gpu_end"]-queued[73], 3),
                                 shown=round(r["presented"]-queued[73], 3) if r["presented"] else None)
                           for r in trace["drawables"] if r["x"] == -146]
        if streamed:
            entry["photo"] = first_change(trace["window_samples"], queued[73])
        runs.append(entry)
    summary = []
    for streamed in (False, True):
        group = [r for r in runs if r["stream"] == streamed]
        summary.append(dict(stream=streamed, windows=len(group),
                            first_shown=sum(73 not in r["resume"]["missing"] for r in group),
                            displayed=sum(r["presented"] for r in group),
                            warmup_missing=sum(len(r["warmup_missing"]) for r in group),
                            idle=sum(r["idle"] for r in group),
                            median_resume_p95_ms=round(median(r["resume"]["enqueue"] for r in group), 3),
                            offsets_px=[r["photo"]["offset_px"] for r in group if streamed]))
    return dict(settings=settings, probes=probes, summary=summary, runs=runs)


if __name__ == "__main__":
    report = run_study(__doc__, sequence, study["capture"], verify)
    for row in report["summary"]:
        print(row)
