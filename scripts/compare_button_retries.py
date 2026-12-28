"""Compare ordered Metal retries without counting repeated draws as new positions."""
import argparse
import json
from pathlib import Path
import runpy
import shutil
from statistics import median

import numpy as np

from button_scroll_metrics import positions_for, reference
from toolbar_metrics import indexed_recordings

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent / "evidence/performance/metal/input-retries"
motion = runpy.run_path(str(HERE / "verify-button-motion.py"))
TAGS = ("before", "after")


def read(path):
    return json.loads(path.read_text())


def archive(raw, folder):
    """Copy only regradable crops, lossless atlases and metrics from a paired capture."""
    folder.mkdir(parents=True, exist_ok=False)
    for build, source in (("before", raw / "baseline"), ("after", raw)):
        dest = folder / build
        dest.mkdir()
        for name in ("results.json", "reversed.txt"):
            shutil.copyfile(source / name, dest / name)
        for theme in ("light", "dark"):
            (dest / theme).mkdir()
            shutil.copyfile(source / theme / "frames.webp", dest / theme / "frames.webp")
            for app in ("swiftui", "layer"):
                for rate in ("60", "120"):
                    cell = Path(theme, app, rate)
                    (dest / cell).mkdir(parents=True)
                    for name in ("timeline.json", "frame-index.bin", "enabled.crop.png",
                                 "disabled.crop.png", "return.crop.png"):
                        shutil.copyfile(source / cell / name, dest / cell / name)


def retries(data):
    """Separate the first recovery attempt, later copies and the late refresh."""
    rows = [r for r in data["drawables"] if r["step"] > 384]
    positions = set(range(385, 402))
    assert {r["step"] for r in rows} == positions
    stats = dict(submissions=len(rows), late_refreshes=0, skipped_first=0, retried=0,
                 first_retry_presented=0, awaiting_success=0, missing=0)
    waits = []
    for step in sorted(positions):
        start = data["events"][step - 1]["ms"]
        frames = [r for r in rows if r["step"] == step]
        assert all(r["completed"] == 1 and r["transaction"] == 0 for r in frames)
        assert all(0 <= r["encoded_ms"] - start < 1000 for r in frames)
        stats["late_refreshes"] += sum(r["encoded_ms"] - start >= 850 for r in frames)
        if frames[0]["presented_ms"] == 0:
            stats["skipped_first"] += 1
            if len(frames) > 1:
                stats["retried"] += 1
                stats["first_retry_presented"] += int(frames[1]["presented_ms"] > 0)
                waits.append(frames[1]["encoded_ms"] - start)
        visible = [(r["presented_ms"], i) for i, r in enumerate(frames) if r["presented_ms"] > 0]
        if not visible:
            stats["missing"] += 1
            continue
        # The renderer can only retire a receipt after the callback, even
        # if the drawable was already presented. Count later submissions
        # of this exact step up to the first successful callback.
        _, first = min(visible)
        confirmed = min(frames[i]["callback_ms"] for _, i in visible)
        stats["awaiting_success"] += sum(r["encoded_ms"] < confirmed for r in frames[first + 1:])
    return stats, waits


def paired_inputs(folders, theme, hz):
    # The paired harness reuses the same SwiftUI trial and alternates
    # which GPUI build runs first at each appearance and rate.
    native = [read(d / theme / "swiftui" / str(hz) / "timeline.json") for d in folders]
    assert native[0] == native[1]
    runs = [read(d / theme / "layer" / str(hz) / "timeline.json") for d in folders]
    order = runs if (theme == "light") == (hz == 60) else runs[::-1]
    prior = native[0]
    for data in order:
        assert data["os"] == prior["os"]
        assert data["start_host_ms"] > prior["start_host_ms"] + prior["observation_end_ms"]
        assert data["process_id"] != prior["process_id"]
        assert not any(data[k] for k in ("reduceMotion", "reduceTransparency", "increaseContrast"))
        prior = data
    return runs


def visible_frames(root, chart):
    paths = [root / app / str(rate) for rate in (60, 120) for app in ("swiftui", "layer")]
    frames, indices = indexed_recordings(paths, root / "frames.webp", (224, 80))
    offsets, _ = positions_for(frames, chart, root)
    first = {}
    for hz in (60, 120):
        path = root / "layer" / str(hz)
        timeline = read(path / "timeline.json")
        ids = indices[path]
        steps = motion["arrivals"](offsets[ids], timeline["frames_ms"], timeline["events"][384]["ms"])
        first[hz] = {step: frames[ids[index]] for step, index in steps.items()}
    return first


def compare(folder):
    roots = [folder / name for name in TAGS]
    chart = reference("stripes")
    report = {name: motion["audit"](root) for name, root in zip(TAGS, roots, strict=True)}
    report["paired"] = {}
    for tag in TAGS:
        result = report[tag]
        result["retries"] = {}
        assert result["restart"]["layer"]["metal"]["settled"]["count"] == 36
        assert result["restart"]["layer"]["stream"]["settled"]["count"] == 36
    waits = {tag: [] for tag in TAGS}
    for theme in ("light", "dark"):
        before, after = [visible_frames(root / theme, chart) for root in roots]
        for hz in (60, 120):
            key = f"{theme}/{hz}"
            shared = sorted(before[hz].keys() & after[hz].keys())
            peaks = [int(np.max(np.abs(before[hz][i].astype(np.int16) - after[hz][i]))) for i in shared]
            report["paired"][key] = dict(common=len(shared), identical=peaks.count(0), peak=max(peaks))
            for tag, data in zip(TAGS, paired_inputs(roots, theme, hz), strict=True):
                counts, delays = retries(data)
                report[tag]["retries"][key] = counts
                waits[tag].extend(delays)
    for tag in TAGS:
        r = report[tag]
        totals = {k: sum(row[k] for row in r["retries"].values())
                  for k in r["retries"]["light/60"]}
        assert totals["submissions"] == r["restart"]["layer"]["pulse_draws"]
        if waits[tag]:
            totals["first_retry_median_ms"] = round(median(waits[tag]), 3)
            totals["first_retry_p95_ms"] = motion["p95"](waits[tag])
        r["totals"] = totals
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=STUDY)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check-recorded", action="store_true")
    mode.add_argument("--archive", type=Path, metavar="RAW", help="Pack a new --against trial into an unused folder")
    if not __debug__:
        parser.error("Run without -O to enable checks")
    args = parser.parse_args()
    if args.archive:
        archive(args.archive, args.folder)
    result = compare(args.folder)
    path = args.folder / "comparison.json"
    if args.check_recorded:
        assert read(path) == result, path
    else:
        path.write_text(json.dumps(result, indent=2) + "\n")
    for tag in TAGS:
        print(tag, result[tag]["totals"])
    print("Matched window crops", result["paired"])
