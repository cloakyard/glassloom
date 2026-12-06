#!/usr/bin/env python3
"""Trace a Brick reversal or sustained stripe motion from local wheel input through presentation and capture."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from button_scroll_metrics import X, Y, mae, masks, positions_for, reference, still
from toolbar_metrics import indexed_recordings, recorded_frames

OFFSETS = np.r_[1:49, 47:-1:-1]
APPS = {"swiftui": "swiftui", "gpui": "default", "layer": "layer"}


def isolated_launch(data, launches, path):
    """Check single-rate process ownership and sequential, non-overlapping observation."""
    pid, start = data["process_id"], data["start_host_ms"]
    assert isinstance(pid, int) and pid > 0 and pid not in launches, (path, "reused process")
    assert start > max(launches.values(), default=0), (path, "overlap or wrong launch order")
    launches[pid] = start + data["observation_end_ms"]


def changes(offsets, times, sustained=False, initial=0):
    """Decode a sweep or reversal without assuming one frame per event."""
    assert len(times) == len(offsets)
    # Each stripe position is visited once. A missing last frame must
    # remain a measurable failure, not become a shorter requested sweep.
    peak = len(offsets) if sustained else offsets.index(48)
    steps = []
    previous = initial
    for i, (x, ms) in enumerate(zip(offsets, times, strict=True)):
        if x != previous and (not sustained or x != 0):
            steps.append((x if i <= peak else 96-x, ms))
        previous = x
    return steps


def restart_changes(offsets, times, restart_ms, initial=0):
    """Assign a repeated position to its leg using the first post-idle input."""
    assert len(offsets) == len(times)
    before = initial
    previous = initial
    steps = []
    for x, ms in zip(offsets, times, strict=True):
        if ms < restart_ms:
            before = x
        if x != previous:
            if ms < restart_ms:
                if x:
                    steps.append((x, ms))
            else:
                # Step 385 is 383 pt. An unchanged frozen frame, regardless
                # of which leg once requested it, earns no restart credit.
                assert 336 <= x < 384, (x, ms, "outside return path")
                steps.append((768-x, ms))
        previous = x
    return before, steps


def restart_metrics(steps, restart_ms):
    resumed = [(i-384, ms) for i, ms in steps if i > 384]
    ids = {i for i, _ in resumed}
    return dict(first_step=resumed[0][0] if resumed else None,
                first_change_ms=round(resumed[0][1]-restart_ms, 3) if resumed else None,
                first_eight=sum(i <= 8 for i in ids), positions=len(ids))


def measure(path, theme, app, chart, check_repeats=False, sweep=None):
    sustained = sweep is not None
    expected = np.arange(1, 385) if sustained else OFFSETS
    restart = sustained and sweep.get("restart", False)
    if restart:
        expected = np.r_[expected, 383:335:-1]
    count = len(expected)
    data = json.loads((path/"timeline.json").read_text())
    assert data["schedule"] == APPS[app] and data["key"] and data["scale"] == 2
    assert data["input"] == "wheel" and data["photo"] == ("stripes" if sustained else "brick") and data["dark"] == (theme == "dark")
    assert data["actions"] == 0 and data["focus"] == -1
    assert not any(data[k] for k in ("increaseContrast", "reduceMotion", "reduceTransparency", "keyboardNavigation"))
    events, receipts, views = (data[k] for k in ("events", "receipts", "views"))
    assert [e["offset"] for e in events] == expected.tolist()
    assert [e["offset"] for e in receipts] == expected.tolist()
    assert all(r["kind"] == 2 and r["step"] == i+1 and events[i]["ms"] <= r["ms"]
               for i, r in enumerate(receipts))
    assert all(a["ms"] < b["ms"] for a, b in zip(receipts, events[1:]))
    if sustained:
        assert data["rate_order"] == sweep["order"] and str(data["requested_hz"]) == path.name
        assert data["maximum_fps"] > 0 and all(e["interval_ms"] > 0 for e in events)
        assert all(e["callback_ms"] <= e["ms"] for e in events)
        assert np.all(np.diff([e["callback_ms"] for e in events]) > 0)
        assert data["observation_end_ms"] - events[-1]["ms"] >= 1999
    else:
        assert events[48]["ms"] - events[47]["ms"] >= 95
    if restart:
        requested = data["restart_requested_ms"]
        resume_ms = events[384]["ms"]
        assert requested - events[383]["ms"] >= 1999
        assert requested <= events[384]["callback_ms"] <= resume_ms
    if app in ("layer", "deferred", "updates"):
        assert all(r["layer_us"] >= 0 for r in receipts)
    else:
        assert all("layer_us" not in r for r in receipts), (path, "unexpected layer request")
    assert np.all(np.diff([v["step"] for v in views]) > 0)
    assert all(1 <= v["step"] <= count and v["offset"] == expected[v["step"]-1]
               and v["ms"] >= receipts[v["step"]-1]["ms"] for v in views)
    times = data["frames_ms"]
    assert times[0] < 0 and np.all(np.diff(times) > 0)
    if restart:
        frames, indices = sweep["recordings"]
        assert len(indices[path]) == len(times), path
        images = frames[indices[path]]
    else:
        images = recorded_frames(path, len(times), compact=True, dimensions=(224, 80))
    final = still(path/"return.png")
    positions, correlation = positions_for(np.concatenate((images, final[None])), chart, path)
    initial = int(positions[0])
    assert sustained or initial == 0
    # A frozen window can carry the previous sweep into the next trial.
    # Never credit that stale position as a response to the new input.
    hold = {}
    if restart:
        hold["view"] = next((v["offset"] for v in reversed(views) if v["ms"] < resume_ms), None)
        hold["stream"], stream = restart_changes(positions[:-1].tolist(), times, resume_ms, initial)
    else:
        stream = changes(positions[:-1].tolist(), times, sustained, initial)
    last = events[-1]["ms"]
    result = dict(os=data["os"], view_count=len(views), stream_steps=len(stream), min_correlation=round(correlation, 5),
                  final=dict(view=views[-1]["offset"], stream=int(positions[-2]), still=int(positions[-1])),
                  last_stream_ms=round(times[-1]-last, 3))
    issues = []
    timings = {}
    if sustained:
        if "launches" in sweep:
            isolated_launch(data, sweep["launches"], path)
            result["process_id"] = data["process_id"]
            result["layer_requests"] = sum("layer_us" in r for r in receipts)
        result["initial_stream"] = initial
        if initial:
            issues.append("stale initial frame")
        if np.any((positions[:-1] == 0) & (np.maximum.accumulate(positions[:-1]) > 0)):
            issues.append("unexpected return to zero")
        event_times = np.array([e["ms"] for e in events])
        if restart:
            result["rgb_sha256"] = hashlib.sha256(images).hexdigest()
            result["before_restart"] = hold
            result["restart"] = dict(idle_ms=round(resume_ms-events[383]["ms"], 3),
                                     link_wait_ms=round(resume_ms-requested, 3),
                                     delivered_hz=round(float(1000/np.mean(np.diff(event_times[384:]))), 2))
        result.update(delivered_hz=round(float(1000/np.mean(np.diff(event_times[:384]))), 2),
                      observation_ms=round(data["observation_end_ms"]-last, 3),
                      maximum_fps=data["maximum_fps"], first_event_ms=round(event_times[0], 3))
        result["stream_vs_still"] = mae((final-images[-1])[sweep["face"]])
        if app != "swiftui":
            # All schedules must draw the same pixels whenever they visit
            # the same position. Compare repeated frames within a run too.
            seen = set()
            for x, image in zip(positions[:-1], images, strict=True):
                digest = hashlib.sha256(image).digest()
                if sweep["pixels"].setdefault(int(x), digest) != digest:
                    issues.append("pixel change at offset "+str(x))
                    break
                seen.add(int(x))
            seen &= {int(expected[i-1]) for i, _ in stream}
            sweep["sets"].append(seen)
    def evaluate(stage, steps):
        ids = [i for i, _ in steps]
        if not np.all(np.diff(ids) > 0):
            issues.append(stage+" out of order")
        if any(ms < events[i-1]["ms"] for i, ms in steps):
            issues.append(stage+" before input")
        if restart:
            result["restart"][stage] = restart_metrics(steps, resume_ms)
            if count not in ids:
                issues.append(stage+" missing restart endpoint")
        timings[stage] = {i: ms-events[i-1]["ms"] for i, ms in steps}
        result[stage+"_missing"] = sorted(set(range(1, count+1))-set(ids))
        result[stage+("_final_ms" if sustained else "_return_ms")] = next(
            (round(ms-last, 3) for step, ms in steps if step == count), None)
    evaluate("stream", stream)
    if app == "swiftui":
        assert "drawables" not in data
    else:
        rows = data["drawables"]
        if sustained:
            # Twelve warmup display callbacks precede the first wheel event.
            # Only a submission of the untouched scene can belong to step 0.
            assert all(r["step"] or (r["image_x_px"] == 0 and r["encoded_ms"] <= events[0]["ms"]) for r in rows)
            rows = [r for r in rows if r["step"]]
        assert rows and np.all(np.diff([r["id"] for r in rows]) > 0)
        assert np.all(np.diff([r["encoded_ms"] for r in rows]) > 0)
        assert all(0 <= -r["image_x_px"] <= 2*max(expected) and r["image_x_px"] % 2 == 0 for r in rows)
        shown = sorted((r for r in rows if r.get("presented_ms", 0) > 0), key=lambda r: r["presented_ms"])
        if not shown:
            assert sustained
            issues.append("no presented drawable")
        for stage, frames, stamp in (("encoded", rows, "encoded_ms"), ("metal", shown, "presented_ms")):
            offsets = [int(-r["image_x_px"]/2) for r in frames]
            result["final"][stage] = offsets[-1] if offsets else None
            stamps = [r[stamp] for r in frames]
            if restart:
                held, steps = restart_changes(offsets, stamps, resume_ms)
                hold[stage] = held if stamps and stamps[0] < resume_ms else None
            else:
                steps = changes(offsets, stamps, sustained)
            evaluate(stage, steps)
        if any(r["step"] < 1 or r["step"] > count or r["step"] != int(r["step"]) for r in rows):
            raise ValueError(f"Invalid step in {path}")
        if any(r["presented_ms"] < r["encoded_ms"] for r in shown):
            issues.append("presentation before encoding")
        if any(r["image_x_px"] != -2 * expected[int(r["step"])-1] for r in rows):
            issues.append("scene differs from latest input")
        if check_repeats:
            # Check the actual encoded positions. A trial label alone cannot
            # establish that the renderer used the experimental scheduling.
            result["repeats_under_32ms"] = sum(
                a["step"] == b["step"] and b["encoded_ms"] - events[int(b["step"])-1]["ms"] < 32
                for a, b in zip(rows, rows[1:]))
            if app.removesuffix("-direct") in ("deferred", "updates") and result["repeats_under_32ms"]:
                issues.append("early repeated submission")
        if sustained:
            # Subtract the first encoding of the requested endpoint. Count
            # subsequent submissions separately from presentation callbacks.
            final_frames = [r for r in rows if r["step"] == count and r["image_x_px"] == -2*expected[-1]]
            if restart:
                idle_frames = [r for r in rows if r["step"] == 384 and r["image_x_px"] == -768]
                result["restart"]["idle_repeats"] = max(0, len(idle_frames)-1)
                if app.removesuffix("-direct") == "updates" and len(idle_frames) > 1:
                    issues.append("unexpected repeat during idle")
            repeats = [r["encoded_ms"]-last for r in final_frames[1:]]
            result.update(repeats_first_second=sum(0 <= ms < 1000 for ms in repeats),
                          repeats_second_second=sum(1000 <= ms < 2000 for ms in repeats),
                          last_submission_ms=round(rows[-1]["encoded_ms"]-last, 3))
            # The keep-alive decision precedes encoding. Retain submissions
            # crossing the one-second boundary in the measured second bin.
            if any(ms >= 1000 for ms in repeats):
                issues.append("submission after one second")
            if app.removesuffix("-direct") == "updates" and repeats:
                issues.append("unexpected repeat after final input")
            if "launches" in sweep:
                # Count the uninterrupted tail of zero presentation callbacks.
                # A missing callback is a separate failure, never a confirmed skip.
                tail = 0
                for row in reversed(rows):
                    if row.get("presented_ms") != 0:
                        break
                    tail += 1
                result["trailing_skips"] = tail
        result.update(submitted=len(rows), transactions=int(sum(r["transaction"] for r in rows)),
                      transaction_skips=sum(r["transaction"] == 1 and r.get("presented_ms") == 0 for r in rows),
                      presented=len(shown), skipped=sum(r.get("presented_ms") == 0 for r in rows),
                      pending=sum("presented_ms" not in r for r in rows),
                      failed_buffers=sum(r.get("completed") != 1 for r in rows),
                      last_metal_ms=round(shown[-1]["presented_ms"]-last, 3) if shown else None)
        if result["failed_buffers"] or result["pending"]:
            issues.append("incomplete callbacks")
    if restart:
        issues.extend(stage+" before restart" for stage, offset in hold.items() if offset != 384)
    issues.extend(stage+" final offset" for stage, offset in result["final"].items() if offset != expected[-1])
    result["outside"] = issues
    return result, timings


def summary(runs, timings, app, rate=None):
    keys = [key for key in runs if key.split("/")[1] == app and (rate is None or key.endswith("/"+str(rate)))]
    trials = [runs[key] for key in keys]
    restart = "restart" in trials[0]
    count = 432 if restart else 384 if rate else 96
    endpoint = 336 if restart else 384 if rate else 0
    result = dict(trials=len(keys), requested=len(keys)*count,
                  evaluated=sum(t["view_count"] for t in trials))
    # A stale chart can coincidentally be at the requested endpoint. It
    # counts as a completed return only if the return step was observed.
    result["correct_endpoints" if rate else "correct_returns"] = sum(
        all(x == endpoint for x in t["final"].values())
        and (not restart or all(count not in t[k] for k in t if k.endswith("_missing")))
        for t in trials)
    if rate:
        result["delivered_hz"] = [t["delivered_hz"] for t in trials]
    if restart:
        result["correct_before_restart"] = sum(all(x == 384 for x in t["before_restart"].values()) for t in trials)
    for stage in (["stream"] if app == "swiftui" else ["stream", "encoded", "metal"]):
        values = [v for key in keys for v in timings[key][stage].values()]
        result[stage] = dict(positions=len(values), median_ms=round(float(np.median(values)), 3) if values else None,
                             p95_ms=round(float(np.percentile(values, 95)), 3) if values else None)
        if restart:
            resumed = [t["restart"][stage] for t in trials]
            result[stage]["restart"] = dict(
                positions=sum(r["positions"] for r in resumed),
                first_eight=sum(r["first_eight"] for r in resumed),
                first_step=[r["first_step"] for r in resumed],
                first_change_ms=[r["first_change_ms"] for r in resumed])
    if app != "swiftui":
        for name in ("submitted", "presented", "skipped", "pending", "failed_buffers", "transactions", "transaction_skips"):
            result[name] = sum(t[name] for t in trials)
        if rate:
            for metric in ("repeats_first_second", "repeats_second_second", "last_submission_ms"):
                result[metric] = [t[metric] for t in trials]
        if "repeats_under_32ms" in trials[0]:
            result["repeats_under_32ms"] = sum(t["repeats_under_32ms"] for t in trials)
        result["stream_only"] = sum(len(set(t["metal_missing"])-set(t["stream_missing"])) for t in trials)
        result["metal_only"] = sum(len(set(t["stream_missing"])-set(t["metal_missing"])) for t in trials)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--defer-repeats", action="store_true")
    mode.add_argument("--sustained", action="store_true")
    mode.add_argument("--isolated", action="store_true", help="One process per schedule, appearance and rate")
    mode.add_argument("--restart", action="store_true", help="Isolated sweeps with 48 reverse steps after idle")
    args = parser.parse_args()
    isolated = args.isolated or args.restart
    sustained = args.sustained or isolated
    defer = args.defer_repeats or sustained
    if defer:
        APPS["deferred"] = "deferred"
    if sustained:
        APPS["updates"] = "updates"
    if isolated:
        APPS.update({"deferred-direct": "deferred-direct", "updates-direct": "updates-direct"})
    assert (args.root/"light"/"updates-direct").exists() == isolated, "Check --isolated"
    assert (args.root/"light"/"deferred").exists() == defer, "Check --defer-repeats"
    assert (args.root/"light"/"updates").exists() == sustained, "Check --sustained"
    chart = reference("stripes" if sustained else "brick")
    order = (args.root/"reversed.txt").read_text().strip()
    assert order in ("yes", "no")
    rates = [120, 60] if order == "yes" else [60, 120]
    runs, timings, shared, launches = {}, {}, {}, {}
    apps = list(APPS)
    if isolated:
        schedules = ["gpui", "layer", "deferred-direct", "deferred", "updates-direct", "updates"]
        apps = ["swiftui", *(reversed(schedules) if order == "yes" else schedules)]
    for theme in ("light", "dark"):
        if args.restart:
            # The same exact crop often appears in all six GPUI schedules.
            folders = [args.root/theme/app/str(rate) for rate in rates for app in apps]
            recordings = indexed_recordings(folders, args.root/theme/"frames.webp", (224, 80))
        for case in (rates if sustained else [f"brick-{i}" for i in range(1, 5)]):
            sweep = None
            if sustained:
                face = (abs(X) < 72) & (abs(Y) < 21)
                for app in apps:
                    folder = args.root/theme/app
                    face &= masks(folder/str(case) if isolated else folder, theme)[1]
                assert face.sum() > 2500
                sweep = dict(order=[case] if isolated else rates, face=face, pixels={}, sets=[])
                if args.restart:
                    sweep.update(restart=True, recordings=recordings)
                if isolated:
                    sweep["launches"] = launches
            for app in apps:
                key = f"{theme}/{app}/{case}"
                runs[key], timings[key] = measure(args.root/key, theme, app, chart, defer, sweep)
            if sweep:
                shared[f"{theme}/{case}"] = len(set.intersection(*sweep["sets"])-{0})
    assert len({t["os"] for t in runs.values()}) == 1
    result = dict(reversed=order == "yes", runs=runs)
    if isolated:
        result["independent_processes"] = len(launches)
    if sustained:
        result["shared_gpui_positions"] = shared
        result["summary"] = {str(rate): {app: summary(runs, timings, app, rate) for app in APPS} for rate in rates}
        result["capture_outside"] = [key for key in sorted(runs) if runs[key]["stream_vs_still"] >= 3]
    else:
        result["summary"] = {app: summary(runs, timings, app) for app in APPS}
    output = args.root/"results.json"
    failures = {key: run["outside"] for key, run in runs.items() if run["outside"]}
    if args.check_recorded:
        assert json.loads(output.read_text()) == result, output
        print("Reproduced recorded presentation results", output, failures, result.get("capture_outside", []))
    else:
        output.write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")
        if failures:
            raise SystemExit(f"Presentation failures {failures}. Results saved in {output}")
        if result.get("capture_outside"):
            raise SystemExit(f"Capture differences above limit {result['capture_outside']}. Results saved in {output}")
        print("All endpoints matched", output)
