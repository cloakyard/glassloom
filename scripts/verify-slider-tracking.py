"""Check rounded slider edits, travel and final redraw against the native recording."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

from toolbar_metrics import recorded_frames

motion = runpy.run_path(str(Path(__file__).with_name("verify-slider-motion.py")))
Recording, section = motion["Recording"], motion["section"]
MODES = ("normal", "layer", "double", "both")
LEGS = {"fast": (60, -10), "out": (-60, 12), "back": (36, -12)}
BASE = Path(__file__).resolve().parents[1]/"evidence/interaction/slider/tracking/before"


# Before 79271f98, smoothing required an accepted early redraw. Current
# builds also ease on the ordinary display callback in two-buffer windows.
# Only recorded results from the old schema use the earlier expectation.
def legacy_tracking(root, check_recorded):
    return check_recorded and "double_buffer_tracking" not in json.loads((root / "results.json").read_text())


def expects_interpolation(mode, legacy):
    return mode in ("swiftui", "smooth") or (mode == "smooth-double" and not legacy)


def snapshot(folder, info):
    with Image.open(folder/"settled.png") as image:
        assert image.size == (720, info["windowHeightPx"])
        # The extra two pixels in a GPUI window are above the content.
        pixels = np.asarray(image.convert("RGB"))[-380:-300, 160:560]
    return section(pixels)


def receipt(folder, theme, mode):
    info = json.loads((folder/"timeline.json").read_text())
    assert info["key"] and info["scale"] == 2 and info["schedule"] == mode
    assert info["dark"] == (theme == "dark") and info["final"] == 5000
    assert not any(info[k] for k in ("increaseContrast", "reduceTransparency", "reduceMotion"))
    return info


def historical(folder, theme, mode):
    # The original failures must remain measurable. Never allow them on a new run.
    info = receipt(folder, theme, mode)
    frames = recorded_frames(folder, len(info["frames_ms"]), dimensions=(400, 80), compact=True)
    width, center = snapshot(folder, info)
    assert section(frames[-1]) == (width, center), "Independent still disagrees with final stream"
    return dict(changes=info["changes"], final_offset_pt=center, final_width_pt=width)


def drawable_limit(mode):
    return 2 if mode in ("double", "both", "smooth-double") else 3


def check_request_policy(info, mode, ordered_double):
    if ordered_double or "drawable_limit" in info:
        limit = info.get("drawable_limit")
        assert type(limit) is int and limit == drawable_limit(mode), ("Wrong Metal drawable count", mode)
    # Only host requests in layer/both increment the refusal counter.
    expected = 45 if mode == "both" and not ordered_double else 0
    assert info["declined"] == expected, ("Unexpected request policy", mode, info["declined"])


def checked(folder, theme, mode, *, ordered_double=False):
    info = receipt(folder, theme, mode)
    if mode != "swiftui":
        # 44 moves and a new press at the rounded 33.78% position.
        assert info["changes"] == 45, ("Missing or repeated edits", folder, info["changes"])
        check_request_policy(info, mode, ordered_double)
    run = Recording(folder, theme, compact=True)
    width, center = snapshot(folder, info)
    assert abs(center) <= 1 and abs(width-19) <= 1, ("Stale final still", folder, center, width)
    assert abs(run.center[-1]-center) <= .5 and abs(run.width[-1]-width) <= .5, "Stale stream"
    row = dict(frames=len(run.times), final_offset_pt=center, final_width_pt=width)
    if mode != "swiftui":
        row.update(changes=info["changes"], declined=info["declined"])
    return run, row


def crossings(run, name):
    # First recorded crossing of each commanded half-step. Start the reverse
    # search after the observed peak, so a late outward frame cannot count.
    origin, delta = LEGS[name]
    commands = run.events[name]
    times, center = run.times, run.center
    start = commands[0]
    if name == "back":
        apex = np.flatnonzero((times >= start-40) & (times <= start+70))
        peak = apex[np.argmax(center[apex])]
        start = max(start, times[peak])
    lags = []
    for i, sent in enumerate(commands):
        hit = np.flatnonzero((times >= max(sent, start)) & (times < sent+100)
                             & ((center-origin)/delta >= i+.5))
        # A rounded SwiftUI turn can fall short of the final midpoint.
        lags.append(round(float(times[hit[0]]-sent), 2) if len(hit) else None)
    return lags


def timing(run):
    values = {name: crossings(run, name) for name in LEGS}
    delays = [ms for row in values.values() for ms in row if ms is not None]
    assert len(delays) >= 25, ("Too few observed half-steps", values)
    return dict(crossing_ms=values, observed=len(delays), median_ms=round(float(np.median(delays)), 2))


def verify(root, *, ordered_double=True):
    report = {"before": {}}
    for theme in ("light", "dark"):
        report["before"][theme] = {
            label: historical(BASE/theme/label, theme, mode)
            for label, mode in (("double", "double"), ("both", "both"),
                                ("dedup-first", "both"), ("dedup-reverse", "both"))}
    if ordered_double:
        report["ordered_double"] = True
    report.update(matrix(root, MODES, ordered_double=ordered_double))
    return report


def travel_errors(native, run):
    # Compare the travel part of each leg, without padding the
    # fast phases with the much longer stationary holds.
    travel = {}
    for name in LEGS:
        a, b = [r.sample(name, center=True)[:20] for r in (native, run)]
        travel[name] = round(float(np.abs(a-b).mean()), 3)
    return travel


def matrix(root, modes, detail=None, *, ordered_double=False):
    report = {"runs": {}, "summary": {}}
    for order in ("first", "reverse"):
        for theme in ("light", "dark"):
            path = root/order/theme
            native, row = checked(path/"swiftui", theme, "swiftui")
            row.update(timing(native))
            report["runs"][f"{order}-{theme}"] = rows = dict(swiftui=row, os=native.os)
            if detail:
                row.update(detail(native, "swiftui"))
            for mode in modes:
                run, result = checked(path/mode, theme, mode, ordered_double=ordered_double)
                scores = motion["score"]([native, run])
                travel = travel_errors(native, run)
                result.update(timing(run), travel_mae_pt=travel, width_mae_pt=scores["mean_pt"])
                if detail:
                    result.update(detail(run, mode))
                rows[mode] = result
    for mode in ("swiftui", *modes):
        samples = [run[mode] for run in report["runs"].values()]
        summary = dict(median_ms=round(float(np.median([r["median_ms"] for r in samples])), 2),
                       observed=sum(r["observed"] for r in samples))
        if mode != "swiftui":
            summary.update(travel_mae_pt=round(float(np.mean([v for r in samples for v in r["travel_mae_pt"].values()])), 3),
                           width_mae_pt=round(float(np.mean([r["width_mae_pt"] for r in samples])), 3))
        report["summary"][mode] = summary
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--rows", action="store_true", help="Grade raw captures in a new rows/ archive without encoding full frames")
    args = parser.parse_args()
    if args.rows:
        if args.check_recorded:
            parser.error("--rows requires a fresh capture and a separate output")
        args.directory = motion["pack_rows"](args.directory, MODES)
    path = args.directory/"results.json"
    # Only the archived pre-0.3 runs expected 45 refusals in "both".
    ordered = not args.check_recorded or "ordered_double" in json.loads(path.read_text())
    report = verify(args.directory, ordered_double=ordered)
    if args.check_recorded:
        assert json.loads(path.read_text()) == report
    else:
        path.write_text(json.dumps(report, indent=2)+"\n")
    for mode, summary in report["summary"].items():
        print(mode, summary)
