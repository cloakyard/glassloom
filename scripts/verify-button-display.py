#!/usr/bin/env python3
"""Compare a window stream with simultaneous fixture-only display capture."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from button_scroll_metrics import X, Y, mae, masks, positions_for, reference, still
from toolbar_metrics import indexed_recordings

SCHEDULES = {"swiftui": "swiftui", "gpui": "default", "updates-direct": "updates-direct"}


def dual(rate, trial):
    # Both configurations occupy the same mean ordinal within a process.
    return (trial in (1, 2)) == (rate == 60)


def transition(offsets, stamps, received, dispatch, end, issues, label):
    """A positive observation requires a different, verified pre-input position."""
    assert len(stamps) == len(received) == len(offsets) and len(stamps)
    assert stamps[0] < 0 and received[0] < 0, "no baseline before input"
    assert np.all(np.diff(stamps) > 0) and np.all(np.diff(received) >= 0)
    # A display buffer can arrive ahead of its intended presentation time.
    # Check both clocks against input without assuming one leads the other.
    assert all(x in (376, 375) for x in offsets), "unexpected chart position"
    assert all(x == 376 for x, t in zip(offsets, stamps) if t < dispatch), "stale baseline"
    changed = [i for i, (x, t) in enumerate(zip(offsets, stamps)) if x == 375 and t <= end]
    if not changed:
        issues.append(label+" missing change")
        return dict(first_ms=None, arrival_ms=None)
    first = changed[0]
    assert received[first] >= dispatch, "change delivered before input"
    if any(x != 375 for x in offsets[first:]):
        issues.append(label+" returned to start")
    if received[first] > end:
        issues.append(label+" delivered after observation")
    return dict(first_ms=round(stamps[first]-dispatch, 3), arrival_ms=round(received[first]-dispatch, 3))


def metal(rows, dispatch, end, repeats, issues):
    assert all(r["step"] == 0 and r["image_x_px"] == -752 and r["encoded_ms"] <= dispatch
               for r in rows if not r["step"])
    frames = [r for r in rows if r["step"]]
    assert frames and all(r["step"] == 1 and r["image_x_px"] == -750 for r in frames)
    assert all(dispatch <= r["encoded_ms"] <= end for r in frames)
    assert all(a["id"] < b["id"] and a["encoded_ms"] < b["encoded_ms"] for a, b in zip(frames, frames[1:]))
    shown = [(r["presented_ms"], i) for i, r in enumerate(frames, 1) if r.get("presented_ms", 0) > 0]
    assert all(frames[i-1]["encoded_ms"] <= ms for ms, i in shown)
    valid = [(ms, i) for ms, i in shown if ms <= end]
    pending = sum("presented_ms" not in r for r in frames)
    skipped = sum(r.get("presented_ms") == 0 for r in frames)
    failed = sum(r.get("completed") != 1 for r in frames)
    if pending or failed:
        issues.append("incomplete callbacks")
    if not valid:
        issues.append("no positive presentation timestamp")
    if not repeats and len(frames) != 1:
        issues.append("unexpected repeat")
    if frames[-1]["encoded_ms"]-dispatch >= 1000:
        issues.append("submission after one second")
    return dict(submitted=len(frames), pending=pending, skipped=skipped, failed_buffers=failed,
                first_encoded_ms=round(frames[0]["encoded_ms"]-dispatch, 3),
                first_ms=round(min(valid)[0]-dispatch, 3) if valid else None,
                first_submission=min(valid)[1] if valid else None,
                last_encoded_ms=round(frames[-1]["encoded_ms"]-dispatch, 3))


def grade(folder, theme, app, rate, trial, chart, face, atlas):
    d = json.loads((folder/"timeline.json").read_text())
    assert d["key"] and d["scale"] == 2 and d["dark"] == (theme == "dark")
    assert d["schedule"] == SCHEDULES[app] and d["actions"] == 0 and d["focus"] == -1
    assert not any(d[k] for k in ("increaseContrast", "reduceMotion", "reduceTransparency", "keyboardNavigation"))
    assert d["photo"] == "stripes" and d["input"] == "wheel" and d["trial"] == trial
    assert d["requested_hz"] == rate and d["rate_order"] == [rate]
    assert d["idle_ms"] >= 1999
    event, = d["events"]
    receipt, = d["receipts"]
    dispatch, end = event["ms"], d["observation_end_ms"]
    assert 0 <= event["callback_ms"] <= dispatch <= receipt["ms"] and end-dispatch >= 1999
    assert event["offset"] == receipt["offset"] == 375 and receipt["kind"] == 2
    assert receipt["step"] == 1 and "layer_us" not in receipt
    view, = [v for v in d["views"] if v["step"]]
    assert view["step"] == 1 and view["offset"] == 375 and receipt["ms"] <= view["ms"] <= end
    paired = dual(rate, trial)
    assert ("display_ms" in d) == ("display_received_ms" in d) == paired
    assert (folder/"display").is_dir() == paired
    issues = []
    final = still(folder/"return.png")
    stop = int(positions_for(final[None], chart, folder)[0][0])
    if stop != 375:
        issues.append("still final position")
    result = dict(paired=paired, process=d["process_id"], os=d["os"], link_wait_ms=round(dispatch, 3),
                  view_ms=round(view["ms"]-dispatch, 3), still=stop, outside=issues)
    frames, indices = atlas
    def stream(path, label, stamps, received):
        images = frames[indices[path]]
        offsets, peak = positions_for(images, chart, path)
        row = transition(offsets, stamps, received, dispatch, end, issues, label)
        # Tile coordinates let the showcase use the same archived pixels.
        changed = np.flatnonzero(offsets == 375)
        row.update(frame_count=len(images), final=int(offsets[-1]), min_correlation=round(peak, 5),
                   before_tile=int(indices[path][0]),
                   changed_tile=int(indices[path][changed[0]]) if len(changed) else None,
                   rgb_sha256=hashlib.sha256(images).hexdigest(), face_vs_still=mae((final-images[-1])[face]))
        if row["face_vs_still"] >= 3:
            issues.append(label+" face difference")
        result[label] = row
        return images[-1].astype(np.int16)
    window = stream(folder, "window", d["frames_ms"], d["received_ms"])
    if paired:
        display = stream(folder/"display", "display", d["display_ms"], d["display_received_ms"])
        result["display_vs_window_face"] = mae((display-window)[face])
        if result["display_vs_window_face"] >= 3:
            issues.append("display and window disagree")
    if app == "swiftui":
        assert "drawables" not in d
    else:
        result["metal"] = metal(d["drawables"], dispatch, end, app == "gpui", issues)
    start = d["start_host_ms"]
    return result, start-d["idle_ms"], start+end


def compare(runs):
    """For each window compare the mean of both dual trials to both controls."""
    def difference(stage, field):
        groups = [[t[stage][field] for t in runs if t["paired"] == paired] for paired in (False, True)]
        assert all(len(g) == 2 for g in groups)
        if any(None in g for g in groups):
            return None
        return round((sum(groups[1])-sum(groups[0]))/2, 3)
    pairs = [r for r in runs if r["paired"]]
    result = dict(window_shift_ms=difference("window", "first_ms"),
                  window_arrival_shift_ms=difference("window", "arrival_ms"))
    if "metal" in runs[0]:
        result["metal_shift_ms"] = difference("metal", "first_ms")
    for field in ("first_ms", "arrival_ms"):
        result["display_minus_window_"+field] = [
            round(r["display"][field]-r["window"][field], 3)
            if r["display"][field] is not None and r["window"][field] is not None else None
            for r in pairs]
    return result


def study(root):
    reverse = (root/"reversed.txt").read_text().strip()
    assert reverse in ("yes", "no")
    rates = [120, 60] if reverse == "yes" else [60, 120]
    gpui = ["gpui", "updates-direct"]
    apps = ["swiftui", *(reversed(gpui) if reverse == "yes" else gpui)]
    runs, comparisons, processes = {}, {}, set()
    chart = reference("stripes")
    previous_end = 0
    for theme in ("light", "dark"):
        folders = []
        for rate in rates:
            for app in apps:
                for trial in range(4):
                    folder = root/theme/app/str(rate)/str(trial)
                    folders.append(folder)
                    if dual(rate, trial):
                        folders.append(folder/"display")
        atlas = indexed_recordings(folders, root/theme/"frames.webp", (224, 80))
        for rate in rates:
            face = (abs(X) < 72) & (abs(Y) < 21)
            for app in apps:
                face &= masks(root/theme/app/str(rate), theme)[1]
            assert face.sum() > 2500
            for app in apps:
                key = f"{theme}/{app}/{rate}"
                trials = []
                for trial in range(4):
                    folder = root/key/str(trial)
                    row, start, end = grade(folder, theme, app, rate, trial, chart, face, atlas)
                    assert start > previous_end, (folder, "overlapping observations")
                    previous_end = end
                    trials.append(row)
                    runs[f"{key}/{trial}"] = row
                pid, = {r["process"] for r in trials}
                assert pid > 0 and pid not in processes
                processes.add(pid)
                comparisons[key] = compare(trials)
    assert len({r["os"] for r in runs.values()}) == 1
    return dict(processes=len(processes), reversed=reverse == "yes", runs=runs, comparisons=comparisons)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    report = study(args.root)
    output = args.root/"results.json"
    misses = {k: v["outside"] for k, v in report["runs"].items() if v["outside"]}
    if args.check_recorded:
        assert json.loads(output.read_text()) == report, output
        print("Reproduced", len(report["runs"]), "observations with", len(misses), "flagged trials")
    else:
        output.write_text(json.dumps(report, indent=2, sort_keys=True)+"\n")
        if misses:
            raise SystemExit(f"Recorded {len(misses)} flagged observations. See {output}")
        print("Display and window checks passed", output)
