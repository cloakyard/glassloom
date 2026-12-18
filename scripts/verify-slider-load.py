#!/usr/bin/env python3
"""Count early slider misses on two CPUs without relaxing the ordinary motion test."""
import argparse
import json
from pathlib import Path
import runpy
from statistics import median

from PIL import Image

slider = runpy.run_path(str(Path(__file__).with_name("verify-slider-linux.py")))

SHOT_TIMES = (32, 60, 155, 205, 440)
MAX_START_DELAY_MS = 60


def capture_times(runs):
    """Summarize all capture intervals, even when a late shot fails the motion check."""
    result = {}
    for backend in ("x11", "wayland"):
        durations, late = [], []
        for order in ("forward", "reverse"):
            for mode in ("intermediate", "direct"):
                key = f"{order}/{backend}/{mode}"
                assert len(runs[key]) == 8
                for leg, shots in enumerate(runs[key]):
                    previous = 0
                    for (start, end), target in zip(shots, SHOT_TIMES, strict=True):
                        assert previous <= start < end and start >= target - 1
                        durations.append(end - start)
                        if start > target + MAX_START_DELAY_MS:
                            late.append(dict(run=key, leg=leg, target_ms=target, start_ms=start))
                        previous = end
        result[backend] = dict(shots=len(durations), median_ms=round(median(durations), 2),
                               max_ms=round(max(durations), 2), late=late)
    return result


def record_times(root):
    traces = {p.parent.relative_to(root).as_posix(): json.loads(p.read_text())
              for p in sorted(root.glob("*/*/*/motion.json"))}
    assert len(traces) == 8
    runs = {key: [leg["shots"] for leg in trace["samples"]] for key, trace in traces.items()}
    methods = {trace.get("capture", "png") for trace in traces.values()}
    assert len(methods) == 1, "mixed screenshot formats"
    capture = methods.pop()
    report = dict(capture=capture, summary=capture_times(runs), intervals_ms=runs)
    (root/"capture.json").write_text(json.dumps(report, indent=2) + "\n")
    for backend, row in report["summary"].items():
        print(f"{backend} {capture} · {row['median_ms']} ms median capture · "
              f"{len(row['late'])}/{row['shots']} started late")


def grade(path, backend, mode, *, first_sample_ms=SHOT_TIMES[0]):
    slider["pointer_steps"](path, backend, 2)
    adapter, = [line.split("=", 1)[1].strip() for line in (path/"vulkan.txt").read_text().splitlines()
                if "deviceName" in line]
    assert adapter
    trace = json.loads((path/"motion.json").read_text())
    assert trace["cpus"] == [0, 1] and trace["focused"] is True
    assert trace["appearance"] in ("light", "dark")
    targets = [line for line in (path/"window.log").read_text().splitlines()
               if line.startswith("glass-target ")]
    direct = str(mode == "direct").lower()
    assert targets and targets[-1] == f"glass-target 720x400 direct={direct}", (path, targets)
    assert all(line.endswith(f" direct={direct}") for line in targets)
    rows = []
    for leg, (event, expected) in enumerate(zip(trace["samples"], [20, 60]*4, strict=True)):
        assert event["direction"] == ("left" if expected == 20 else "right")
        assert event["value"] == expected
        moves = event["moves"]
        assert len(moves) == 10 and moves[-1] == 0
        assert all(15 <= b-a < 60 for a, b in zip(moves, moves[1:])), moves
        previous = 0
        errors, widths = [], []
        for i, ((start, end), target) in enumerate(zip(event["shots"], (first_sample_ms, *SHOT_TIMES[1:]), strict=True)):
            assert previous <= start < end and target-1 <= start <= target + MAX_START_DELAY_MS, (path, start, end)
            previous = end
            center, width, white = slider["silhouette"](path, f"{leg}-{i}", 2)
            assert white < 10, (path, leg, i, white)
            errors.append(abs(center-(55+2.5*expected)))
            widths.append(width)
        held = widths[-1]
        assert errors[-1] <= 1 and 24 <= held <= 27, (path, leg, errors, widths)
        rows.append(dict(error_pt=errors, width_pt=widths,
                         stretch=max(widths[:2]) >= held+1, recoil=min(widths[2:4]) <= held-1))
    _, width, white = slider["measure"](path, "settled", 2, 60)
    assert trace["value"] == 60 and 15 <= width <= 20 and white >= 80
    return dict(adapter=adapter, appearance=trace["appearance"], drags=rows, released_width_pt=width)


def verify(root):
    runs = {}
    matched = 0
    for order in ("forward", "reverse"):
        for backend in ("x11", "wayland"):
            for mode in ("intermediate", "direct"):
                key = f"{order}/{backend}/{mode}"
                runs[key] = grade(root/key, backend, mode)
            # Compare only the held endpoints and final release across paths.
            # The earlier samples are measured against their own capture times.
            pair = root/order/backend
            for name in ["settled.png", *(f"{i}-4.png" for i in range(8))]:
                with Image.open(pair/"direct"/name) as a, Image.open(pair/"intermediate"/name) as b:
                    assert a.convert("RGB").tobytes() == b.convert("RGB").tobytes(), (pair, name)
                matched += 1
    assert len({(r["adapter"], r["appearance"]) for r in runs.values()}) == 1
    totals = {}
    for mode in ("intermediate", "direct"):
        rows = [row for key, run in runs.items() if key.endswith("/"+mode) for row in run["drags"]]
        totals[mode] = dict(drags=len(rows), misses_by_sample=[sum(r["error_pt"][i] > 1 for r in rows)
                                                               for i in range(5)],
                            stretch=sum(r["stretch"] for r in rows), recoil=sum(r["recoil"] for r in rows))
    return dict(totals=totals, matched_endpoint_pairs=matched, runs=runs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    if not args.check_recorded:
        record_times(args.root)
    result = verify(args.root)
    path = args.root/"summary.json"
    if args.check_recorded:
        assert result == json.loads(path.read_text())
    else:
        path.write_text(json.dumps(result, indent=2)+"\n")
    print("Two-CPU slider replay", result["totals"])
