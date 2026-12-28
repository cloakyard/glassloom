"""Compare moving glass only at offsets seen in both window recordings."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np

from button_scroll_metrics import X, Y, mae, masks, positions_for, reference
from toolbar_metrics import indexed_recordings

STUDY = Path(__file__).resolve().parents[1] / "evidence/interaction/apple-27/button-motion"
APPS = ("swiftui", "layer")
RATES = (60, 120)


def arrivals(positions, stamps, restart):
    """Find the first frame at each position of the outward sweep, excluding idle repeats."""
    assert len(stamps) == len(positions)
    stamps = np.asarray(stamps)
    assert np.isfinite(stamps).all() and np.isfinite(restart) and np.all(np.diff(stamps) > 0)
    sweep = positions[stamps < restart]
    assert len(sweep) and sweep[0] == 0 and sweep[-1] == 384 and (sweep[1:] >= sweep[:-1]).all()
    indices = np.flatnonzero(np.diff(sweep)) + 1
    return {int(sweep[i]): int(i) for i in indices}


def p95(values):
    return round(float(np.quantile(values, .95, method="inverted_cdf")), 3)


def timing(stamps, events, first, rate):
    # A missed position can lengthen the visible gap. Never divide by
    # the number of positions skipped or count a duplicate as progress.
    ms = np.asarray([stamps[i] for i in first.values()])
    latency = ms - [events[step-1]["ms"] for step in first]
    assert (latency >= 0).all()
    gaps = np.diff(ms)
    return dict(visible=len(ms), latency_p95_ms=p95(latency), gap_p95_ms=p95(gaps),
                longest_gap_ms=round(float(gaps.max()), 3),
                gaps_over_1_5_periods=int((gaps > 1500/rate).sum()))


def presentation(events, drawables):
    """Use presentedTime, never callback delivery, and one displayed submission per step."""
    first = {}
    for row in drawables:
        step = row["step"]
        if not 1 <= step <= 384:
            continue
        stamp = row["presented_ms"]
        assert np.isfinite(stamp) and stamp >= 0
        if stamp and (step not in first or stamp < first[step]["presented_ms"]):
            first[step] = row
    samples = np.array([[events[step-1]["ms"], row["encoded_ms"], row["gpu_end_ms"],
                         row["presented_ms"]] for step, row in first.items()])
    assert first and np.isfinite(samples).all()
    stages = np.diff(samples, axis=1)
    assert (stages >= 0).all()
    total = samples[:, 3] - samples[:, 0]
    return dict(displayed=len(samples), event_to_encode_p95_ms=p95(stages[:, 0]),
                encode_to_gpu_end_p95_ms=p95(stages[:, 1]),
                gpu_end_to_present_p95_ms=p95(stages[:, 2]),
                event_to_present_p95_ms=p95(total),
                majority_after_gpu=int((2 * stages[:, 2] > total).sum()))


def optics(native, glass, steps, face):
    # Soundings is the 92 × 28 pt large capsule at 2×. Distance is in
    # physical pixels from the ideal silhouette, negative on the inside.
    distance = np.hypot(np.maximum(abs(X) - 64, 0), Y) - 28
    rim = (distance >= -4) & (distance < 0)
    adjacent = np.diff(steps) == 1
    assert len(steps) == len(native) == len(glass) and adjacent.any()
    delta = glass.astype(np.int16) - native
    stats = dict(shared=len(steps), adjacent=int(adjacent.sum()))
    regions = {
        "face": face, "rim": rim, "shadow": (distance >= 0) & (distance < 4),
        "top": rim & (abs(X) < 64) & (Y < 0),
        "bottom": rim & (abs(X) < 64) & (Y > 0),
        "ends": rim & (abs(X) >= 64),
    }
    for label, mask in regions.items():
        error = delta[:, mask]
        # Subtracting consecutive residuals is the difference between
        # each renderer's RGB change at the same two adjacent offsets.
        change = np.diff(error, axis=0)[adjacent]
        stats[label] = dict(pixels=int(mask.sum()), mean=mae(error),
                            signed=round(float(error.mean()), 3), change=mae(change),
                            change_p95=p95(abs(change).mean(axis=(1, 2))))
    return stats


def audit(folder):
    review = runpy.run_path(str(STUDY.parent / "confirmed-input/review.py"))
    # Reuse the endpoint and Metal retry checks. Their timestamps are
    # independent of the window movie and cannot be compared to SwiftUI.
    report = dict(restart=review["study"](folder), sweeps={})
    # JSON object keys are strings even for the numbered Metal attempts.
    layer = report["restart"]["layer"]
    layer["first_displayed_submission"] = {
        str(key): count for key, count in layer["first_displayed_submission"].items()
    }
    chart = reference("stripes")
    for theme in ("light", "dark"):
        root = folder / theme
        paths = [root / app / str(rate) for rate in RATES for app in APPS]
        frames, indices = indexed_recordings(paths, root / "frames.webp", (224, 80))
        offsets, _ = positions_for(frames, chart, root)
        for rate in RATES:
            face = (abs(X) < 72) & (abs(Y) < 21)
            images, pair = {}, {}
            for app in APPS:
                path = root / app / str(rate)
                data = json.loads((path / "timeline.json").read_text())
                assert data["requested_hz"] == rate and data["key"] and data["scale"] == 2
                assert data["dark"] == (theme == "dark") and data["photo"] == "stripes"
                assert data["schedule"] == app and data["input"] == "wheel"
                assert [e["offset"] for e in data["events"][:384]] == list(range(1, 385))
                stamps = data["frames_ms"]
                ids = indices[path]
                first = arrivals(offsets[ids], stamps, data["events"][384]["ms"])
                pair[app] = timing(stamps, data["events"], first, rate)
                if app == "layer":
                    pair["metal"] = presentation(data["events"], data["drawables"])
                    assert pair["metal"]["displayed"] == layer["sweep"][f"{theme}/{app}/{rate}"]["displayed"]
                images[app] = {x: frames[ids[i]] for x, i in first.items()}
                face &= masks(path, theme)[1]
            assert face.sum() > 2500
            shared = sorted(images["swiftui"].keys() & images["layer"].keys())
            aligned = [np.stack([images[app][x] for x in shared]) for app in APPS]
            pair["optics"] = optics(*aligned, shared, face)
            report["sweeps"][f"{theme}/{rate}"] = pair
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    if not __debug__:
        cli.error("Run without -O to validate the recordings")
    cli.add_argument("folder", type=Path, default=STUDY, nargs="?")
    cli.add_argument("--output", type=Path, help="Keep a comparison beside the new study")
    cli.add_argument("--check-recorded", action="store_true")
    args = cli.parse_args()
    result = audit(args.folder)
    path = args.output or args.folder / "motion.json"
    if args.check_recorded:
        assert json.loads(path.read_text()) == result, path
    else:
        path.write_text(json.dumps(result, indent=2) + "\n")
    for name, pair in result["sweeps"].items():
        print(name, pair)
