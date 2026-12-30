"""Inspect ordered AppKit wheel updates from enqueue through Metal presentation."""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
import json
from pathlib import Path

if __package__:
    from .frame_study import PHOTOS, check_pacing, grade, p95, timestamp
else:
    from frame_study import PHOTOS, check_pacing, grade, p95, timestamp


CALLBACK_CLOCKS = ("acquired", "scheduled_callback", "completed_callback", "presented_callback")


def dispatch_overlap(queued, handled, previous_start, previous_draw):
    """Bound time in the preceding draw's last drawable wait while this event was pending.

    The prior wait lies between its handler and its encode stamp. A retry can
    follow an earlier submission of the same scene. Count only the last wait
    and never include a GPU completion or presentation in the dispatch clock.
    """
    if previous_draw is None:
        return dict(before_encode_ms=0., remaining_ms=handled-queued,
                    wait_min_ms=0., wait_max_ms=0.)
    encoded = previous_draw["encoded"]
    wait = previous_draw["drawable_wait_ms"]
    # The acquisition hook (when present) runs just after the timed wait.
    # Its timestamp tightens the upper bound without assuming zero hook cost.
    latest = previous_draw.get("acquired", encoded)
    assert previous_start <= queued <= handled and previous_start + wait <= latest <= encoded <= handled
    before = max(0., encoded-queued)
    upper = min(wait, max(0., latest-queued))
    lower = max(0., wait-(queued-previous_start))
    # The endpoints can coincide within floating point cancellation.
    return dict(before_encode_ms=before, remaining_ms=handled-max(encoded, queued),
                wait_min_ms=min(lower, upper), wait_max_ms=upper)


def inspect(trace):
    """Return one entry per input. A positive retry can recover a skipped submission."""
    case = trace["case"]
    # Match the release probe's accepted inputs even when the caller hasn't
    # supplied a study matrix. Python otherwise treats 1 and True as equal.
    assert all(type(case[k]) is int for k in ("width", "count", "hz"))
    assert 960 <= case["width"] <= 3840 and case["count"] in (1, 8, 24) and case["hz"] in (60, 120)
    assert case["mode"] in ("opaque", "independent", "shared", "renderer", "travel", "travel-shared")
    assert case["count"] > 1 or case["mode"] not in ("shared", "travel-shared")
    layer = trace.get("layer")
    expected = dict(requests=144, callbacks=0, created=0, dropped=0, live_start=1, live_end=1)
    assert "metal_link" not in trace and isinstance(layer, dict) and all(
        type(layer.get(k)) is int and layer[k] == n for k, n in expected.items()
    ), "Expected ordered wheel input"
    assert all(type(i) is int for i, _, _ in trace["updates"])
    assert all(type(i) is int for i, _ in trace["wheel_queued"])
    stats = grade(trace, **case, wheel=True, record_failed_delivery=True)
    rows = trace["drawables"]
    assert rows, "No Metal submissions"
    check_pacing(trace, "standard", limit=rows[0]["limit"])
    assert stats["order_valid"], "Cannot attribute a tied or reversed presentation"
    starts = {i: t for i, t, _ in trace["updates"]}
    queued = dict(trace["wheel_queued"])
    assert [i for i, _ in trace["wheel_queued"]] == list(starts), "Missing or repeated wheel input"
    assert all(timestamp(t) and t <= starts[i] and (i == 1 or starts[i-1] < t)
               for i, t in queued.items()), "Invalid enqueue clock"
    pause = trace.get("restart_ms")
    if "restart_ms" in trace:
        assert type(pause) is int and 100 <= pause <= 5000
        assert case["mode"] in ("travel", "travel-shared")
        assert queued[73] - starts[72] >= pause, "Missing requested restart gap"
    # Callbacks can arrive late and out of order. Use Metal's timestamps for
    # presentation. Keep the host's observation time as a separate measurement.
    submissions = {i: [] for i in starts}
    shown = []
    last_encoded = 0
    for row in rows:
        i = int(-row["x"] / trace["scale"])
        assert not {"link_tick", "link_target", "link_deadline"}.intersection(row), "Linked drawable"
        assert "presented" in row and "gpu_end" in row, "Incomplete Metal callbacks"
        assert last_encoded <= row["encoded"], "Reordered submission"
        last_encoded = row["encoded"]
        assert i == 144 or row["encoded"] < starts[i + 1], "Encoded a stale scene"
        if pause is not None:
            for key in CALLBACK_CLOCKS:
                assert timestamp(row.get(key)) and row[key] <= trace["end"], f"Invalid {key}"
            assert starts[i] + row["drawable_wait_ms"] <= row["acquired"] <= row["encoded"]
            assert row["encoded"] <= row["scheduled_callback"]
            assert row["gpu_end"] <= row["completed_callback"]
            assert max(row["encoded"], row["presented"]) <= row["presented_callback"]
        else:
            assert not any(k in row for k in CALLBACK_CLOCKS), "Missing restart metadata"
        submissions[i].append(row)
        if row["presented"]:
            shown.append((row["presented"], i))
    shown.sort()
    stamps = [t for t, _ in shown]
    assert all(a[1] <= b[1] for a, b in zip(shown, shown[1:]))
    frames = []
    for i, attempts in submissions.items():
        prior = submissions.get(i-1)
        frame = dict(step=i, enqueued=queued[i], handled=starts[i],
                     dispatch_ms=starts[i]-queued[i], submissions=len(attempts),
                     previous_draw=dispatch_overlap(queued[i], starts[i], starts.get(i-1),
                                                    prior[-1] if prior else None),
                     skipped=sum(r["presented"] == 0 for r in attempts))
        frames.append(frame)
        # A zero presentation timestamp still has a receipt. Compare the
        # first attempt, including a skip, against the next input's clocks.
        # Positive leads mean the completion arrived before the next enqueue
        # or the next GPU draw finished before this receipt, respectively.
        if pause is not None and attempts and i+1 in queued:
            draw = attempts[0]
            frame["first_attempt"] = dict(
                next_enqueue_after_completion_ms=queued[i+1]-draw["completed_callback"],
                receipt_after_next_enqueue_ms=draw["presented_callback"]-queued[i+1])
            if submissions[i+1]:
                frame["first_attempt"]["receipt_after_next_gpu_ms"] = (
                    draw["presented_callback"]-submissions[i+1][0]["gpu_end"])
        visible = min((r for r in attempts if r["presented"]), key=lambda r: r["presented"], default=None)
        if visible is None:
            frame["state"] = "skipped" if attempts else "unsubmitted"
            continue
        gpu_end, presented = visible["gpu_end"], visible["presented"]
        # Count presentations strictly between GPU end and this position’s
        # first visible submission. These are observations, not queue slots.
        begin = bisect_right(stamps, gpu_end)
        older = []
        for pos in range(begin, len(shown)):
            t, step = shown[pos]
            if t >= presented:
                break
            older.append(step)
        # A later submission can be displayed first even when both callbacks
        # have positive timestamps. Only a real skip counts as recovery.
        frame.update(state="shown" if attempts[0]["presented"] else "recovered",
                     queue_to_screen_ms=presented-queued[i],
                     drawable_wait_ms=visible["drawable_wait_ms"],
                     gpu_ms=visible["gpu_ms"], post_gpu_ms=presented-gpu_end,
                     intervening_steps=older,
                     repeat_presentations=sum(shown[j-1][1] == shown[j][1]
                                              for j in range(max(1, begin), begin+len(older))),
                     first_intervening_to_screen_ms=presented-stamps[begin] if older else 0.)
        if pause is not None:
            frame.update(acquire_to_encode_ms=visible["encoded"]-visible["acquired"],
                         gpu_callback_lag_ms=visible["completed_callback"]-gpu_end,
                         presentation_callback_lag_ms=visible["presented_callback"]-presented)
    return frames


def summarize(frames):
    visible = [f for f in frames if "queue_to_screen_ms" in f]
    fields = ("queue_to_screen_ms", "drawable_wait_ms", "acquire_to_encode_ms",
              "gpu_ms", "post_gpu_ms", "gpu_callback_lag_ms", "presentation_callback_lag_ms")
    # Every input reached its handler, even when its scene never appeared.
    timings = {"dispatch": p95([f["dispatch_ms"] for f in frames])} if frames else {}
    timings.update({k.removesuffix("_ms"): p95([f[k] for f in visible])
                    for k in fields if visible and k in visible[0]})
    return dict(inputs=len(frames), shown=len(visible),
                missing=[f["step"] for f in frames if "queue_to_screen_ms" not in f],
                recovered=[f["step"] for f in visible if f["state"] == "recovered"],
                p95_ms=timings,
                earlier_presentations=dict(sorted(Counter(str(len(f["intervening_steps"]))
                                                          for f in visible).items())),
                repeats=sum(f["repeat_presentations"] for f in visible))


def dispatch_summary(frames):
    """Keep dropped positions in input accounting. Bounds include all dispatches."""
    return dict(inputs=len(frames),
                queued_before_previous_encode=sum(f["previous_draw"]["before_encode_ms"] > 0
                                                  for f in frames),
                p95_ms={k.removesuffix("_ms"): p95([f["previous_draw"][k] for f in frames])
                        for k in frames[0]["previous_draw"]})


def repeat_work(trace):
    """Classify attempts after validating the trace and the wheel event order."""
    starts = {i: t for i, t, _ in trace["updates"]}
    queued = dict(trace["wheel_queued"])
    draws = defaultdict(list)
    for row in trace["drawables"]:
        draws[int(-row["x"] / trace["scale"])].append(row)
    # Zero denotes an explicit skip. Callback arrival order is not display order.
    first = {i: min(shown, key=lambda r: r["presented"]) for i, rows in draws.items()
             if (shown := [r for r in rows if r["presented"]])}
    # Each measured enqueue gets one observation. Include earlier warmups,
    # count each step once, and never infer occupancy from drawable counts.
    waiting = Counter(str(sum(j < i and r["presented"] > t for j, r in first.items()))
                      for i, t in queued.items() if i > 24)
    counts = Counter(windows=1, submissions=len(trace["drawables"]), repeats=0,
                     duplicates=0, queued_duplicates=0, awaiting_first=0, recovered=0, overtook=0,
                     failed_retries=0, late_refreshes=0, missing=len(queued)-len(first))
    events = []
    for i, rows in draws.items():
        original = rows[0]
        for n, row in enumerate(rows[1:], 2):
            counts["repeats"] += 1
            encoded = row["encoded"]
            next_queued = i+1 in queued and queued[i+1] <= encoded
            if first.get(i) is row:
                kind = "overtook" if original["presented"] else "recovered"
            elif not first.get(i) or not any(r["presented"] for r in rows[:n-1]):
                kind = "failed_retries"
            elif (not next_queued and 900 <= encoded-original["encoded"] < 1000
                  and first[i]["presented"] <= encoded and encoded < trace["end"]-1000):
                # A long hold, like the final step, may get a scheduled
                # refresh. Its timing is consistent with that opportunity.
                kind = "late_refreshes"
            else:
                kind = "duplicates"
                counts["queued_duplicates"] += int(next_queued)
                counts["awaiting_first"] += int(encoded < first[i]["presented"])
            counts[kind] += 1
            events.append(dict(step=i, attempt=n, kind=kind, gpu_ms=row["gpu_ms"],
                               encoded_ms=encoded, first_encoded_ms=original["encoded"],
                               original_presented_ms=original["presented"],
                               first_presented_ms=first[i]["presented"] if i in first else None,
                               presented_ms=row["presented"], next_queued=next_queued,
                               next_enqueue_ms=queued.get(i+1), next_handler_ms=starts.get(i+1)))
    return counts, waiting, events


def window_restart(trace, frames, *, source="window_samples"):
    """Read the moving test photograph independently of drawable timestamps."""
    from base64 import b64decode
    from math import isfinite

    assert trace.get("restart_ms") and trace["scale"] == 2
    display = source == "display_samples"
    assert source in ("window_samples", "display_samples")
    if display:
        from statistics import correlation

        assert trace[source] and trace["window_samples"], "Both capture streams are required"
        assert trace[source] != trace["window_samples"], "Duplicated window capture"
        # The display and window can differ in rasterization and color space.
        # Reject unrelated backgrounds without requiring identical pixels.
        held_rows = [b64decode(trace[k][0][2], validate=True)
                     for k in ("window_samples", "display_samples")]
        assert all(len(r) == 704 for r in held_rows), "Unexpected photograph width"
        match = correlation(*held_rows)
        assert match >= .8, f"Mismatched photograph strips (correlation {match:.6f}, minimum 0.8)"
    start = frames[72]["enqueued"]
    times, rows = [], []
    for pts, arrival, data in trace[source]:
        assert all(isfinite(t) for t in (pts, arrival)) and start-225 <= pts <= start+180
        assert 0 <= arrival <= trace["end"], "Capture callback outside the trace"
        # A display stream may deliver a buffer before its scheduled presentation.
        # Keep both clocks ordered and confirm the change follows the input on both.
        assert (display or pts <= arrival) and (
            not times or (times[-1][0] < pts and times[-1][1] <= arrival)
        ), "Window sample order"
        row = b64decode(data, validate=True)
        assert len(row) == 704, "Unexpected photograph width"
        times.append((pts, arrival))
        rows.append(row)

    # A long rest can reduce the idle stream to 30 Hz. Require a stable
    # reference across at least 120 ms, including the last idle interval.
    held = [i for i, (pts, _) in enumerate(times) if pts < start]
    assert len(held) >= 5, "Insufficient window history"
    last = held[-1]
    assert times[last][0] - times[0][0] >= 120 and start - times[last][0] <= 40
    base = rows[last]
    assert all(rows[i] == base for i in held), "Photograph moved before restart"
    # One input moves the photograph two pixels. Compare every integer
    # offset so a one-pixel mismatch cannot be rounded to a valid input.
    stationary = 0
    for first in range(last+1, len(rows)):
        if rows[first] == base:
            continue
        # A color conversion can move a stationary row by a code value.
        # Demand the same unique shift under both L1 and squared error.
        costs = []
        for k in range(17):
            delta = [a-b for a, b in zip(rows[first][:688], base[k:k+688], strict=True)]
            costs.append((sum(abs(x) for x in delta), sum(x*x for x in delta), k))
        (error, squared, shift), (runner_up, _, _) = sorted(costs)[:2]
        best, second = sorted(costs, key=lambda row: row[1])[:2]
        assert (best[2] == shift and error * 2 < runner_up and squared * 3 < second[1]
                and shift % 2 == 0), "Ambiguous displacement"
        if shift:
            break
        stationary += 1
    else:
        raise ValueError("No displacement observed after restart")
    pts, arrival = times[first]
    step = 72 + shift // 2
    assert frames[step-1]["handled"] <= min(pts, arrival), "Window changed before the matching input"
    presented = next(f for f in frames[72:] if "queue_to_screen_ms" in f)
    return dict(held=len(held), changed_stationary=stationary, offset_px=shift,
                error=error, second_error=runner_up, squared_error=squared, second_squared_error=second[1],
                sample_step=step, sample_ms=round(pts-start, 3), arrival_ms=round(arrival-start, 3),
                sampled_step_receipt=frames[step-1]["state"], metal_step=presented["step"],
                metal_ms=round(presented["enqueued"]-start+presented["queue_to_screen_ms"], 3))


def wheel_schedule(trace):
    """Separate time since the last test wheel from GPUI's input clock."""
    assert trace.get("restart_ms"), "Scheduling requires a wheel restart"
    last = trace["updates"][-1][1]
    counts = Counter()
    tail = []
    for draw in trace["drawables"]:
        reason = draw.get("schedule")
        age = draw.get("schedule_elapsed_ns")
        assert reason in ("forced", "requested_draw", "requested", "ordinary", "active_draw",
                          "animation_eligible", "short_animation", "retry_reserve", "repeat_input", "repeat_idle"), reason
        assert draw.get("schedule_has_input") is True and type(age) is int and age >= 0
        counts[reason] += 1
        if draw["encoded"] >= last:
            tail.append(dict(reason=reason, encoded_after_wheel_ms=round(draw["encoded"] - last, 3),
                             input_age_ms=round(age / 1e6, 3), final_idle=draw["encoded"] >= trace["end"] - 1000))
    return dict(branches=counts, final_step=tail)


def report(trace, step=None, all_steps=False, dispatch=False, *, repeats=False):
    if ((step is not None and (type(step) is not int or not 1 <= step <= 144))
            or sum((step is not None, all_steps, dispatch, repeats)) > 1):
        raise ValueError("Select one step from 1 to 144, all steps, slow dispatches or repeats")
    frames = inspect(trace)
    measured = frames[24:]
    detail = {}
    if "window_open_ms" in trace:
        detail["wheel_schedule"] = wheel_schedule(trace)
    if "window_samples" in trace:
        photo = trace.get("photo", "coffee")
        assert photo in PHOTOS, "Unknown photograph"
        detail["photo"] = photo
        detail["window_restart"] = window_restart(trace, frames)
    if "display_samples" in trace:
        assert "window_samples" in trace, "Display sampling requires the matching window"
        detail["display_restart"] = window_restart(trace, frames, source="display_samples")
    if repeats:
        counts, waiting, events = repeat_work(trace)
        detail["repeat_work"] = dict(counts=counts, prior_pending_at_enqueue=waiting, events=events)
        selected = [f for f in frames if f["submissions"] > 1 or f["state"] != "shown"]
    elif step is not None:
        selected = [frames[step - 1]]
    elif all_steps:
        selected = frames
    else:
        # Surface dropped changes even if the remaining latencies look good.
        selected = [f for f in frames if f["state"] != "shown"]
        metric = "dispatch_ms" if dispatch else "queue_to_screen_ms"
        selected += sorted((f for f in measured if f["state"] == "shown"),
                           key=lambda f: f[metric], reverse=True)[:5]
    attempts = {f["step"]: [] for f in selected}
    for row in trace["drawables"]:
        step_id = int(-row["x"] / trace["scale"])
        if step_id in attempts:
            attempts[step_id].append(row)
    for f in selected:
        f["attempts"] = attempts[f["step"]]
    return dict(case=trace["case"], limit=trace["drawables"][0]["limit"],
                measured_dispatch=dispatch_summary(measured),
                warmup=summarize(frames[:24]), measured=summarize(measured), steps=selected, **detail)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    capture = parser.add_mutually_exclusive_group()
    capture.add_argument("--capture-window", type=Path, metavar="PROBE",
                        help="Create a new ordered 1080p Mac restart trace with window samples")
    capture.add_argument("--capture-paired", type=Path, metavar="PROBE",
                         help="Also sample the same photo strip on the display, filtered to the probe window")
    parser.add_argument("--photo", choices=PHOTOS, help="Capture a built-in test photo (default coffee)")
    parser.add_argument("--hz", choices=(60, 120), type=int, help="Input rate during capture (default 120)")
    parser.add_argument("--schedule", action="store_true",
                        help="Record GPUI scheduling decisions and time since input during capture")
    choose = parser.add_mutually_exclusive_group()
    choose.add_argument("--step", type=int, help="Inspect position 1–144, including all attempts")
    choose.add_argument("--all", action="store_true", help="Include every step and submission")
    choose.add_argument("--dispatch", action="store_true",
                        help="Include delivery failures and the five slowest measured wheel dispatches")
    choose.add_argument("--repeats", action="store_true",
                        help="Attribute repeated draws and show all affected or missing steps")
    args = parser.parse_args()
    if not __debug__ or (args.step is not None and not 1 <= args.step <= 144):
        parser.error("Use assertions and a position from 1 to 144")
    probe = args.capture_window or args.capture_paired
    if (args.hz or args.photo or args.schedule) and not probe:
        parser.error("--hz, --photo and --schedule apply only to a new capture")
    if probe:
        from tempfile import TemporaryDirectory
        if __package__:
            from .frame_study import capture_case
        else:
            from frame_study import capture_case

        if args.trace.exists():
            parser.error("Choose an unused trace path")
        with TemporaryDirectory() as temp:
            out = Path(temp) / "trace.json"
            capture_case(out, probe.resolve(strict=True), 1920, 24, "travel-shared",
                         args.hz or 120, wheel=True, layer="ordered", restart_ms=3000,
                         window_stream=True, display_stream=bool(args.capture_paired), photo=args.photo,
                         schedule=args.schedule)
            with args.trace.open("x") as dest:
                dest.write(out.read_text())
    trace = json.loads(args.trace.read_text())
    print(json.dumps(report(trace, args.step, args.all, args.dispatch, repeats=args.repeats), indent=2, allow_nan=False))
