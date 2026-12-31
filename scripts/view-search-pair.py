#!/usr/bin/env python3
"""Build an offline iPad Search viewer from two check-search-pair.py reports."""
import argparse
import base64
import json
import math
from pathlib import Path
import re
import struct

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent / "evidence/interaction/convergence/search-web/tablet/drag/presented"


def read_run(folder, taps=False, *, rim=False):
    report = json.loads((folder / "results.json").read_bytes())
    if not re.fullmatch(r"glassloom-[a-f0-9]{16}", report["module"]):
        raise ValueError(f"Unexpected module in {folder}")
    origin = report.get("origin", "lift")
    if origin not in ("press", "lift"):
        raise ValueError(f"Unknown sample origin in {folder}")
    run = {"module": report["module"], "origin": origin, "sheets": []}
    if report.get("matched"):
        if taps or any(report[source + suffix].get("appearance") != appearance
                       for suffix, appearance in (("", "light"), ("Dwell", "dark"))
                       for source in ("Native", "Web")):
            raise ValueError(f"Inconsistent matched appearance in {folder}")
        run["matched"] = True
    count = 12 if taps else 10
    if taps:
        run["taps"] = True
    for suffix in ("Taps", "Repeat") if taps else ("", "Dwell"):
        path = folder / (f"{suffix.lower()}.png" if taps else f"turns{suffix}.png")
        png = path.read_bytes()
        # 2 columns × (2 gestures × count samples), each crop is 590 × 60.
        if (png[:16] != b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" or
                png[16:26] != struct.pack(">IIBB", 1180, 120*count, 8, 0)):
            raise ValueError(f"Expected a 1180 × {120*count} grayscale sheet at {path}")
        sheet = {"image": base64.b64encode(png).decode("ascii"), "rows": []}
        # Order matches the two gesture strips in check-search-pair.py.
        schedules = ([[300, 620, 720, 880, 1080], [300, 460, 660, 740, 840]] if suffix else
                     [[300, 620, 820, 980, 1180], [300, 460, 560, 640, 740]])
        if taps:
            schedules = ["tap", "hold"]
        for speed, schedule in enumerate(schedules):
            for source in ("Native", "Web"):
                takes = report[source + suffix]["takes"]
                if len(takes) != 2 or takes[speed]["schedule"] != schedule:
                    raise ValueError(f"Wrong speed or pause in {path} for {source}")
                take = takes[speed]
                times = take["previewMs"]
                if (len(times) != count or not all(math.isfinite(t) for t in times)
                        or any(a > b for a, b in zip(times, times[1:]))):
                    raise ValueError(f"Invalid preview times in {path} for {source}")
                if not 0 <= take["crossingFrames"] <= take["frames"] or take["frames"] < 10:
                    raise ValueError(f"Invalid frame count in {path} for {source}")
                if rim and not 0 < times[-1] < schedule[0]:
                    raise ValueError(f"No held sample before movement in {path} for {source}")
                row = {k: take[k] for k in ("previewMs", "crossingFrames", "frames")}
                if origin == "press":
                    first, broad = take["firstMs"], take["broadMs"]
                    lift = take["liftMs"]
                    if taps:
                        if (not 0 <= first <= broad or not 0 < lift < times[-1]
                                or not 0 <= take["lateFrames"] <= take["frames"]
                                or times[0] >= 0 or abs(times[5]-lift) > 35):
                            raise ValueError(f"Invalid stationary timing in {path}")
                        row.update(lift=round(lift, 1), settled=take["settledMs"], late=take["lateFrames"],
                                   gone=take["capGoneMs"])
                    elif not 0 <= first <= broad <= lift or times[0] >= 0 or times[-1] >= lift:
                        raise ValueError(f"Invalid press timing in {path}")
                    row.update(first=first, broad=broad)
                    if source == "Web" and "response" in take:
                        down = take["response"]["down"]
                        row["marker"] = down["markerMs"]
                        if "eventToLastMs" in down:
                            row["issued"] = down["eventToLastMs"]
                        if "aligned" in take:
                            row["aligned"] = take["aligned"]
                            row["residual"] = take["movieClock"]["p90Ms"]
                            row["backend"] = take["page"]["backend"]
                            row["gone"] = take["capGoneMs"]
                sheet["rows"].append(row)
        run["sheets"].append(sheet)
    return run


def check_pipeline(runs, probe):
    """Keep missing receipts distinct from a deliberate uninstrumented run."""
    if probe and runs[0]["module"] != runs[1]["module"]:
        raise ValueError("Measure probe overhead on the same Web build")
    backends = set()
    for i, run in enumerate(runs):
        for sheet in run["sheets"]:
            for row in sheet["rows"][1::2]:
                backends.add(row.get("backend"))
                for edge in ("down", "up"):
                    times = row.get("aligned", {}).get(edge, {})
                    keys = ["receivedMs", "firstDrawMs", "issuedMs"]
                    if not probe or i:
                        keys.append("observedMs")
                    elif "observedMs" in times:
                        raise ValueError("The first recording must use --bridge without --completion")
                    if any(type(times.get(k)) not in (int, float) or not math.isfinite(times[k]) for k in keys):
                        raise ValueError("Missing or invalid WebKit timing measurement")
    if probe and (len(backends) != 1 or None in backends):
        raise ValueError("Use the same renderer for both recordings")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--press", action="store_true", help="compare the first touch response")
    parser.add_argument("--rim", action="store_true", help="inspect the held tab edges on the two press strips")
    parser.add_argument("--taps", action="store_true", help="compare a tap and hold in opposite launch orders")
    parser.add_argument("--caps", action="store_true", help="compare matched light and dark tab ends")
    parser.add_argument("--pipeline", action="store_true", help="inspect command and display timing from UIKit input")
    parser.add_argument("--probe", action="store_true", help="compare --bridge and --completion on one Web build")
    parser.add_argument("--before", type=Path)
    parser.add_argument("--after", type=Path)
    args = parser.parse_args()
    if args.probe:
        if not args.before or not args.after:
            parser.error("Pass --before BRIDGE_REPORT and --after COMPLETION_REPORT")
        args.pipeline = True
    if args.pipeline:
        args.caps = True
        args.before = args.before or ROOT / "pipeline/before"
        args.after = args.after or ROOT / "pipeline/after"
    if args.caps:
        args.rim = True
        args.before = args.before or ROOT / "caps/before"
        args.after = args.after or ROOT / "caps/after"
    if args.rim:
        if args.taps:
            parser.error("--rim requires the paired turn recordings")
        args.press = True
        args.before = args.before or ROOT / "glide"
        args.after = args.after or ROOT / "rim"
    root = ROOT / "press" if args.press else ROOT
    if args.taps:
        if args.press:
            parser.error("--taps uses two launch orders from one paired recording")
        folder = ROOT.parents[1] / "clock/presented"
        runs = [read_run(path, taps=True) for path in (args.before or folder, args.after or folder / "after")]
    else:
        runs = [read_run(path, rim=args.rim) for path in (args.before or root / "before", args.after or root / "after")]
    if any(run["origin"] != ("press" if args.press or args.taps else "lift") for run in runs):
        parser.error("Both recordings must use the requested time origin")
    if runs[0].get("matched") != runs[1].get("matched") or args.caps and not runs[0].get("matched"):
        parser.error("Use two matched runs to compare the same artwork and titles")
    template = (HERE / "search-pair.html").read_text()
    if args.rim:
        runs[0]["inspectRim"] = True
    if args.pipeline:
        try:
            check_pipeline(runs, args.probe)
        except ValueError as error:
            parser.error(str(error))
        runs[0]["pipeline"] = True
        runs[0]["probe"] = args.probe
    data = json.dumps(runs, allow_nan=False, separators=(",", ":")).replace("<", r"\u003c")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x") as output:
        output.write(template.replace("__CAPTURES__", data))
    print(args.output)
