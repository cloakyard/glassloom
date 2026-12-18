#!/usr/bin/env python3
"""Join visible slider paint tags with Wayland presentation-time feedback."""
import argparse
import base64
from collections import Counter
from dataclasses import dataclass
import json
from pathlib import Path
import runpy
from statistics import median
import tempfile

dispatch = runpy.run_path(str(Path(__file__).with_name("verify-slider-dispatch.py")))
SCHEDULES = ("standard", "early", "painted", "presented")
# The fixture runs on Linux even when the archive is read on another OS.
LINUX_CLOCK_MONOTONIC = 1


@dataclass
class Commit:
    tag: int
    request: int
    returned: int | None = None
    receipt: int | None = None
    shown: int | None = None
    flags: int | None = None


def feedback(lines):
    """Each draw gets one terminal event. A redraw can reuse a paint tag."""
    clocks = []
    commits = {}
    paints = {}
    for line in lines:
        if line.startswith("slider-trace "):
            _, stamp, kind, tag, value = line.split()
            if kind == "paint":
                paints[int(tag)] = (int(stamp), float(value))
            continue
        if not line.startswith("glass-presentation "):
            continue
        _, event, key, *args = line.split()
        key = int(key)
        if event == "clock":
            clocks.append(key)
        elif event == "request":
            tag, start = map(int, args)
            assert key == len(commits) + 1, "missing or duplicate request"
            assert tag == len(paints) and paints[tag][0] <= start, "wrong paint tag"
            commits[key] = Commit(tag, start)
        else:
            assert key in commits, "unknown request"
            draw = commits[key]
            if event == "returned":
                stamp, drawn = args
                assert drawn == "true" and draw.returned is None, "failed or duplicate draw"
                draw.returned = int(stamp)
                assert draw.returned >= draw.request, "draw returned before request"
            else:
                assert draw.returned is not None and draw.receipt is None, "unexpected feedback"
                if event == "shown":
                    draw.receipt, draw.shown, refresh, seq, draw.flags = map(int, args)
                    # The compositor can present while the renderer is returning.
                    assert draw.request <= draw.shown <= draw.receipt, "invalid presentation time"
                    assert min(refresh, seq, draw.flags) >= 0, "invalid presentation metadata"
                else:
                    assert event == "discarded", "unknown presentation event"
                    draw.receipt, = map(int, args)
                assert draw.receipt >= draw.returned, "receipt precedes draw return"
    assert clocks == [LINUX_CLOCK_MONOTONIC], "requires wp_presentation with CLOCK_MONOTONIC"
    assert commits and all(c.receipt is not None for c in commits.values()), "missing feedback"
    return paints, list(commits.values())


def timing(shown_ns, interval_ms):
    # The capture fixture rounds the start and end to hundredths of a millisecond.
    start, end = interval_ms
    if shown_ns < round(start * 1e6) - 5000:
        return "before"
    if shown_ns > round(end * 1e6) + 5000:
        return "after"
    return "during"


def grade(folder, theme, schedule):
    # Reuse the motion checks including the original move and screenshot deadlines.
    result = dispatch["grade"](folder, "wayland", theme, schedule)
    samples = json.loads((folder/"motion.json").read_text())["samples"]
    paints, commits = feedback((folder/"window.log").read_text().splitlines())
    shown = [c for c in commits if c.shown is not None]
    assert shown and all(a.shown <= b.shown for a, b in zip(shown, shown[1:])), "presentation order"
    result["commits"] = len(commits)
    result["discarded"] = len(commits) - len(shown)
    result["flags"] = sorted({c.flags for c in shown})
    for sample, drag in zip(samples, result["drags"], strict=True):
        last = sample["last_command_ns"]
        tag = drag["target_tag"]
        end = last + round(drag["shots"][-1]["interval_ms"][1] * 1e6) + 5000
        # The first paint can be skipped or discarded. Find the first shown
        # commit for this value within this drag, not a later return to it.
        target = next((c for c in shown if c.tag >= tag and c.shown <= end
                       and paints[c.tag][1] == drag["value"]), None)
        assert target is not None, f"no presentation for target paint {tag}"
        shot = drag["shots"][0]
        if schedule == "presented":
            assert timing(target.receipt - last, shot["interval_ms"]) == "before", "early readback"
        drag["shown_tag"] = target.tag
        drag["shown_vs_first_capture"] = timing(target.shown - last, shot["interval_ms"])
        for name in ("request", "returned", "shown", "receipt"):
            drag[name + "_ms"] = round((getattr(target, name) - last) / 1e6, 3)
        for shot in drag["shots"]:
            # A captured frame can precede the display timestamp. Require the
            # corresponding paint to have reached the renderer by capture end.
            upper = last + round(shot["interval_ms"][1] * 1e6) + 5000
            assert any(c.tag == shot["tag"] and c.request <= upper for c in commits), "undrawn tag"
    return result


def summarize(drags):
    counts = Counter((d["shown_vs_first_capture"], d["shots"][0]["result"] == "at target")
                     for d in drags)
    return dict(drags=len(drags), first_capture={
        phase: dict(hit=counts[phase, True], miss=counts[phase, False])
        for phase in ("before", "during", "after")},
        misses_by_sample=[sum(d["shots"][i]["result"] != "at target" for d in drags) for i in range(5)],
        median_paint_ms=round(median(d["paint_ms"] for d in drags), 3),
        median_shown_ms=round(median(d["shown_ms"] for d in drags), 3),
        median_paint_to_shown_ms=round(median(d["shown_ms"] - d["paint_ms"] for d in drags), 3),
        median_feedback_delay_ms=round(median(d["receipt_ms"] - d["shown_ms"] for d in drags), 3),
        max_shown_ms=max(d["shown_ms"] for d in drags))


def verify(root, pack=None):
    runs, totals = {}, {}
    for schedule in SCHEDULES:
        rows = []
        for theme in ("light", "dark"):
            key = f"{schedule}/{theme}/wayland"
            with dispatch["windows"](root/key) as folder:
                runs[key] = grade(folder, theme, schedule)
                if pack:
                    dispatch["pack_run"](folder, pack/key)
            rows.extend(runs[key]["drags"])
        totals[schedule] = summarize(rows)
    assert len({r["adapter"] for r in runs.values()}) == 1, "mixed adapters"
    return dict(totals=totals, runs=runs)


def write_report(root, result, path):
    """Embed the same lossless frames used by the grader in a portable report."""
    atlases = {}
    for key in result["runs"]:
        with tempfile.TemporaryDirectory() as temp:
            source = root/key
            if not (source/"windows.webp").exists():
                dispatch["pack_run"](source, Path(temp))
                source = Path(temp)
            atlases[key] = base64.b64encode((source/"windows.webp").read_bytes()).decode("ascii")
    payload = json.dumps(dict(**result, atlases=atlases), separators=(",", ":"))
    template = Path(__file__).with_name("slider-presentation.html").read_text()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(template.replace("{{TRACE}}", payload.replace("<", r"\u003c")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--pack", type=Path, help="archive exact RGB frames and presentation events")
    mode.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--report", type=Path, help="write a self-contained HTML viewer")
    args = parser.parse_args()
    result = verify(args.root, args.pack)
    if args.pack:
        assert verify(args.pack) == result, "archive changed the measurements"
    path = (args.pack or args.root)/"summary.json"
    if args.check_recorded:
        assert result == json.loads(path.read_text()), "recorded presentation results changed"
    else:
        path.write_text(json.dumps(result, indent=2) + "\n")
    if args.report:
        write_report(args.pack or args.root, result, args.report)
    print(json.dumps(result["totals"], indent=2))
