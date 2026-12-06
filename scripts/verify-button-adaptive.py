#!/usr/bin/env python3
"""Grade a continuous sweep, immediate reversal and one isolated restart."""
import argparse
import hashlib
import json
from pathlib import Path
from typing import NamedTuple

import numpy as np

from button_scroll_metrics import X, Y, mae, masks, positions_for, reference, still
from toolbar_metrics import indexed_recordings

EXPECTED = list(range(1, 385)) + list(range(383, 334, -1))
SCHEDULES = {"swiftui": "swiftui", "gpui": "default", "adaptive": "adaptive", "timeout": "timeout"}


def movement(offsets, stamps, events, issues, name):
    """Collapse repeats and count each leg independently, including a lost peak."""
    assert len(offsets) == len(stamps)
    previous, changed = 0, []
    for x, ms in zip(offsets, stamps):
        if x != previous:
            changed.append((int(x), ms))
        previous = x
    restart = events[432]["ms"]
    first = [(x, ms) for x, ms in changed if ms < restart]
    last = [(x, ms) for x, ms in changed if ms >= restart]
    peak = max((x for x, _ in first), default=0)
    if peak != 384:
        issues.append(name+" missed turn")
    # Without a registered apex, the last outward position can belong to
    # either leg. Do not assign it by guessing a frame latency.
    steps = []
    if peak == 384:
        turn = next(i for i, (x, _) in enumerate(first) if x == 384)
        steps = [(x if i <= turn else 768-x, ms) for i, (x, ms) in enumerate(first)]
        if not all(1 <= step <= 432 and ms >= events[step-1]["ms"] for step, ms in steps):
            issues.append(name+" unrelated to input")
        if any(a[0] >= b[0] for a, b in zip(steps, steps[1:])):
            issues.append(name+" out of order")
    if not first or first[-1][0] != 336:
        issues.append(name+" missed return")
    if [x for x, _ in last] != [335]:
        issues.append(name+" missed isolated step")
    return dict(peak=peak, positions=len(first), final=previous,
                before_idle=first[-1][0] if first else None,
                missing=sorted(set(range(1, 433))-{s for s, _ in steps}) if peak == 384 else None,
                isolated_ms=round(last[0][1]-restart, 3) if last and last[0][0] == 335 else None)


def decisions(rows, stops, events, mode, issues):
    """A positive callback must belong to this step and precede the stop decision."""
    frames = {}
    for r in rows:
        frames.setdefault(r["step"], []).append(r)
    assert all(a["step"] < b["step"] for a, b in zip(stops, stops[1:]))
    if mode == "default":
        assert not stops
    for stop in stops:
        step, ms = stop["step"], stop["ms"]
        assert 1 <= step <= len(events) and step in frames
        assert events[step-1]["ms"] <= ms and (step == len(events) or ms <= events[step]["ms"])
        group = frames[step]
        confirmed = any(r.get("presented_ms", 0) > 0 and r["callback_ms"] <= ms for r in group)
        if stop["confirmed"]:
            assert mode == "adaptive" and confirmed, "stale or unobserved confirmation"
        else:
            assert ms-group[0]["encoded_ms"] >= 120, "premature timeout"
            assert mode == "timeout" or not confirmed, "ignored confirmation"
        if group[-1]["encoded_ms"] > ms:
            issues.append(f"submission after stop at {step}")
    result = {}
    for step, name in [(432, "return"), (433, "isolated")]:
        group = frames.get(step, [])
        sent = events[step-1]["ms"]
        shown = [(r["presented_ms"], i) for i, r in enumerate(group, 1) if r.get("presented_ms", 0) > 0]
        stop = next((s for s in stops if s["step"] == step), None)
        if mode != "default" and not stop:
            issues.append(name+" missing stop")
        if not shown:
            issues.append(name+" no positive timestamp")
        result[name] = dict(submitted=len(group),
                            first_submission=min(shown)[1] if shown else None,
                            first_ms=round(min(shown)[0]-sent, 3) if shown else None,
                            last_encoded_ms=round(group[-1]["encoded_ms"]-sent, 3) if group else None,
                            reason=("confirmed" if stop["confirmed"] else "timeout") if stop else None,
                            stop_ms=round(stop["ms"]-sent, 3) if stop else None)
    return result


def grade(path, theme, app, rate, chart, face, recordings, pixels, *, spacing_order=None, observations=None):
    d = json.loads((path/"timeline.json").read_text())
    assert d["key"] and d["scale"] == 2 and d["dark"] == (theme == "dark")
    assert d["actions"] == 0 and d["focus"] == -1 and d["schedule"] == SCHEDULES[app]
    assert not any(d[k] for k in ("increaseContrast", "reduceMotion", "reduceTransparency", "keyboardNavigation"))
    assert d["input"] == "wheel" and d["photo"] == "stripes"
    assert d["requested_hz"] == rate and d["rate_order"] == [rate]
    events, receipts = d["events"], d["receipts"]
    assert [e["offset"] for e in events] == [r["offset"] for r in receipts] == EXPECTED
    assert all(e["callback_ms"] <= e["ms"] <= r["ms"] and r["kind"] == 2 and r["step"] == i
               and "layer_us" not in r for i, (e, r) in enumerate(zip(events, receipts), 1))
    assert all(a["ms"] < b["ms"] for a, b in zip(receipts, events[1:]))
    assert d["restart_requested_ms"] - events[431]["ms"] >= 1999
    assert d["restart_requested_ms"] <= events[432]["callback_ms"]
    assert d["observation_end_ms"] - events[432]["ms"] >= 1999
    views = d["views"]
    assert all(1 <= v["step"] <= 433 and v["offset"] == EXPECTED[v["step"]-1]
               and v["ms"] >= receipts[v["step"]-1]["ms"] for v in views)
    assert all(a["step"] < b["step"] for a, b in zip(views, views[1:]))
    issues = []
    atlas, indices = recordings
    images = atlas[indices[path]]
    times = d["frames_ms"]
    assert len(times) == len(images) and times[0] < 0 and np.all(np.diff(times) > 0)
    final = still(path/"return.png")
    positions, corr = positions_for(np.concatenate((images, final[None])), chart, path)
    assert positions[0] == 0
    if positions[-1] != 335:
        issues.append("still missed isolated step")
    if app != "swiftui":
        for x, image in zip(positions[:-1], images):
            digest = hashlib.sha256(image).digest()
            if pixels.setdefault(int(x), digest) != digest:
                issues.append(f"pixel mismatch at {x}")
                break
    result = dict(process=d["process_id"], os=d["os"], outside=issues, still=int(positions[-1]),
                  face_vs_still=mae((final-images[-1])[face]), min_correlation=round(corr, 5),
                  rgb_sha256=hashlib.sha256(images).hexdigest(),
                  delivered_hz=round(431000/(events[431]["ms"]-events[0]["ms"]), 2),
                  turn_gap_ms=round(events[384]["ms"]-events[383]["ms"], 3),
                  view=movement([v["offset"] for v in views], [v["ms"] for v in views], events, issues, "view"),
                  window=movement(positions[:-1].tolist(), times, events, issues, "window"))
    if result["face_vs_still"] >= 3:
        issues.append("window face difference")
    if app == "swiftui":
        assert "drawables" not in d
    else:
        rows = [r for r in d["drawables"] if r["step"]]
        assert all(r["image_x_px"] == 0 and r["encoded_ms"] < events[0]["ms"]
                   for r in d["drawables"] if not r["step"])
        assert all(a["id"] < b["id"] and a["encoded_ms"] < b["encoded_ms"] for a, b in zip(rows, rows[1:]))
        assert all(1 <= r["step"] <= 433 and r["encoded_ms"] >= events[r["step"]-1]["ms"]
                   and r["image_x_px"] == -2*EXPECTED[r["step"]-1] for r in rows)
        shown = sorted((r for r in rows if r.get("presented_ms", 0) > 0), key=lambda r: r["presented_ms"])
        assert all(r["presented_ms"] >= r["encoded_ms"] for r in shown)
        result.update(submitted=len(rows), pending=sum("presented_ms" not in r for r in rows),
                      skipped=sum(r.get("presented_ms") == 0 for r in rows),
                      failed_buffers=sum(r.get("completed") != 1 for r in rows),
                      stops=len(d["repeat_stops"]),
                      rest=decisions(rows, d["repeat_stops"], events, SCHEDULES[app], issues))
        if result["pending"] or result["failed_buffers"]:
            issues.append("incomplete callbacks")
        for stage, frames, stamp in [("encoded", rows, "encoded_ms"), ("metal", shown, "presented_ms")]:
            result[stage] = movement([int(-r["image_x_px"]/2) for r in frames],
                                     [r[stamp] for r in frames], events, issues, stage)
            if result[stage]["missing"]:
                issues.append(stage+" skipped movement")
        if any(r["last_encoded_ms"] is not None and r["last_encoded_ms"] >= 1000 for r in result["rest"].values()):
            issues.append("submission after one second")
    assert ("spacing_order" in d) == (spacing_order is not None), "use --spacing only for controlled pairs"
    paired = observations is not None
    assert ("display_ms" in d) == ("display_received_ms" in d) == (path/"display").is_dir() == paired
    display = None
    if paired:
        folder = path/"display"
        captured = atlas[indices[folder]]
        stamps = d["display_ms"]
        assert len(stamps) == len(captured) and stamps[0] < 0 and np.all(np.diff(stamps) > 0)
        display, score = positions_for(captured, chart, folder)
        assert display[0] == 0
        result["display"] = movement(display.tolist(), stamps, events, issues, "display")
        result["display"].update(rgb_sha256=hashlib.sha256(captured).hexdigest(),
                                 min_correlation=round(score, 5),
                                 face_vs_still=mae((final-captured[-1])[face]))
        if result["display"]["face_vs_still"] >= 3:
            issues.append("display face difference")
    if spacing_order is not None:
        result["spacing"] = input_pairs(d, result, spacing_order == "yes", positions[:-1],
                                        display=display, observations=observations)
    return result, d["start_host_ms"], d["start_host_ms"]+d["observation_end_ms"]


def outward_frames(positions, stamps, events, received=None):
    """Only grade the six blocks whose positions never recur on the return."""
    assert len(positions) == len(stamps)
    if received is not None:
        assert len(received) == len(stamps) and received[0] < 0
        assert np.all(np.diff(received) >= 0)
    seen = set()
    previous = 0
    for i, (x, stamp) in enumerate(zip(positions, stamps)):
        if 1 <= x <= 288:
            dispatch = events[int(x)-1]["ms"]
            assert previous <= x and stamp >= dispatch, "unrelated outward frame"
            # A display buffer may arrive ahead of its presentation time.
            assert received is None or received[i] >= dispatch, "premature delivery"
            seen.add(int(x))
        previous = max(x, previous)
    return seen


def overlap(steps, window, display):
    """Do not equate identical frame counts with identical positions."""
    w, d = set(steps) & window, set(steps) & display
    return dict(both=len(w & d), window_only=len(w - d), display_only=len(d - w),
                neither=len(steps)-len(w | d))


class Pair(NamedTuple):
    gap_ms: float
    first_window: bool
    first_display: bool
    second_display: bool


def matched_pairs(reference, candidate):
    """Same position, rate, appearance, spacing mode and similar actual gap."""
    assert reference.keys() == candidate.keys()
    ids = [s for s in reference if abs(reference[s].gap_ms - candidate[s].gap_ms) <= 0.25]

    def counts(trial):
        return dict(first_window=sum(trial[s].first_window for s in ids),
                    first_display=sum(trial[s].first_display for s in ids),
                    second_display=sum(trial[s].second_display for s in ids))
    return dict(max_gap_difference_ms=0.25, pairs=len(ids), first_steps=ids,
                swiftui=counts(reference), gpui=counts(candidate))


def input_pairs(data, row, reverse, positions, *, display=None, observations=None):
    """Grade the first and second steps separately, even when the stream misses the turn."""
    assert data["spacing_order"] == ("short-first" if reverse else "even-first")
    events = data["events"]
    assert len(events) == 433
    groups = {"even": [], "short": []}
    for i in range(0, 432, 2):
        a, b = events[i:i+2]
        short = (i // 12 % 4 in (0, 3)) == reverse
        if short:
            assert a["callback_ms"] == b["callback_ms"] and a["target_ms"] == b["target_ms"]
            assert b["ms"] - a["ms"] >= 0.999
        else:
            assert a["callback_ms"] < b["callback_ms"]
        if i:
            assert events[i-1]["callback_ms"] < a["callback_ms"]
        groups["short" if short else "even"].append(i+1)
    assert events[431]["callback_ms"] < events[432]["callback_ms"]

    stages = {"view": {entry["step"] for entry in data["views"]}}
    if "drawables" in data:
        frames = data["drawables"]
        stages["encoded"] = {f["step"] for f in frames}
        stages["metal"] = {f["step"] for f in frames if f.get("presented_ms", 0) > 0}
    for name, seen in stages.items():
        if row[name]["missing"] is not None:
            assert sorted(set(range(1, 433))-seen) == row[name]["missing"]
    # A window stream with no visible peak cannot distinguish the two legs.
    if row["window"]["missing"] is not None and not any(
            issue in row["outside"] for issue in ("window out of order", "window unrelated to input")):
        stages["window"] = set(range(1, 433))-set(row["window"]["missing"])

    # The first six 48-step blocks never recur on the return leg.
    # They remain identifiable even when the recording misses the apex.
    outward = outward_frames(positions, data["frames_ms"], events, data.get("received_ms"))
    early_stages = {**stages, "window": outward}
    if display is not None:
        visible = outward_frames(display, data["display_ms"], events, data["display_received_ms"])
        early_stages["display"] = visible
    if "window" in stages:
        assert outward == stages["window"].intersection(range(1, 289)), "inconsistent outward decode"
    result = {}
    for name, first in groups.items():
        assert len(first) == 108 and sum(s > 384 for s in first) == 12
        gaps = [events[s]["ms"]-events[s-1]["ms"] for s in first]
        bucket = dict(pairs=len(first), min_ms=round(min(gaps), 3),
                      median_ms=round(float(np.median(gaps)), 3), max_ms=round(max(gaps), 3),
                      under_4_ms=sum(g < 4 for g in gaps))
        for stage, seen in stages.items():
            bucket[stage] = dict(first=sum(s in seen for s in first),
                                 second=sum(s+1 in seen for s in first),
                                 both=sum(s in seen and s+1 in seen for s in first))
        early = [s for s in first if s <= 288]
        assert len(early) == 72
        bucket["outward"] = dict(pairs=len(early), median_ms=round(float(np.median(gaps[:72])), 3))
        for stage, seen in early_stages.items():
            bucket["outward"][stage] = dict(first=sum(s in seen for s in early),
                                            second=sum(s+1 in seen for s in early))
        if display is not None:
            bucket["outward"]["agreement"] = dict(first=overlap(early, outward, visible),
                                                  second=overlap([s+1 for s in early], outward, visible))
            observations[name] = {s: Pair(g, s in outward, s in visible, s+1 in visible)
                                  for s, g in zip(early, gaps)}
        # Retain both intended and delivered spacing. SwiftUI and GPUI
        # can resume at different times after the same requested sleep.
        bucket["gap_bins"] = []
        for low, high in [(0, 2), (2, 3), (3, 4), (4, float("inf"))]:
            ids = [s for s, g in zip(first, gaps) if low <= g < high]
            bucket["gap_bins"].append(dict(from_ms=low, pairs=len(ids),
                                           first_views=sum(s in stages["view"] for s in ids)))
        result[name] = bucket
    return result


def study(root, *, spacing=False, display=False):
    assert not display or spacing, "use --display with --spacing"
    order = (root/"reversed.txt").read_text().strip()
    assert order in ("yes", "no")
    rates = [120, 60] if order == "yes" else [60, 120]
    apps = ["gpui", "adaptive", "timeout"]
    if order == "yes":
        apps.reverse()
    apps.insert(0, "swiftui")
    runs, processes, previous = {}, set(), 0
    chart = reference("stripes")
    for theme in ("light", "dark"):
        folders = [root/theme/app/str(rate) for rate in rates for app in apps]
        if display:
            folders += [p/"display" for p in folders]
        recordings = indexed_recordings(folders, root/theme/"frames.webp", (224, 80))
        pixels = {}
        for rate in rates:
            face = (abs(X) < 72) & (abs(Y) < 21)
            for app in apps:
                face &= masks(root/theme/app/str(rate), theme)[1]
            assert face.sum() > 2500
            observed = {}
            for app in apps:
                key = f"{theme}/{app}/{rate}"
                row, start, end = grade(root/key, theme, app, rate, chart, face, recordings, pixels,
                                        spacing_order=order if spacing else None,
                                        observations=observed.setdefault(app, {}) if display else None)
                if display and app != "swiftui":
                    for mode, stats in row["spacing"].items():
                        stats["matched"] = matched_pairs(observed["swiftui"][mode], observed[app][mode])
                assert start > previous and row["process"] > 0 and row["process"] not in processes
                previous = end
                processes.add(row["process"])
                runs[key] = row
    assert len({r["os"] for r in runs.values()}) == 1
    return dict(processes=len(processes), reversed=order == "yes", runs=runs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--spacing", action="store_true", help="check interleaved short and even pairs")
    parser.add_argument("--display", action="store_true", help="grade simultaneous filtered display crops")
    args = parser.parse_args()
    report = study(args.root, spacing=args.spacing, display=args.display)
    output = args.root/"results.json"
    misses = {k: v["outside"] for k, v in report["runs"].items() if v["outside"]}
    if args.check_recorded:
        assert json.loads(output.read_text()) == report, output
        print("Reproduced adaptive measurements", misses)
    else:
        output.write_text(json.dumps(report, indent=2, sort_keys=True)+"\n")
        if misses:
            raise SystemExit(f"Flagged trials {misses}. Results saved in {output}")
        print("All presentation checks passed", output)
