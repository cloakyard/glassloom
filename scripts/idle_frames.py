"""Compare standard or ordered Metal wheel input and redraws during pauses."""
from functools import partial
from statistics import median

from frame_study import capture_case, check_pacing, grade, misses_latency, p95, timestamp, warmup_metrics
from paired_frames import paired_cases, run_study, verify_runs


WINDOWS = ((1920, "independent"), (3840, "shared"))
PAUSES = {24: 125, 48: 250, 72: 500, 96: 750, 120: 1500}


def sequence():
    return paired_cases([(w, mode, hz) for w, mode in WINDOWS for hz in (120, 60)])


def capture_run(path, binary, width, mode, hz, *, holds=False, ordered=False):
    trace = capture_case(path, binary, width, 24, mode, hz, wheel=True, holds=holds,
                         layer="ordered" if ordered else "0")
    # Stop before opening the remaining windows if a stationary scene changed cost.
    workload(trace)


def workload(trace):
    work = {(r["lenses"], r["copies"], r["copied_pixels"]) for r in trace["drawables"]}
    assert len(work) == 1, f"Expected one backdrop workload (lenses, copies, pixels), got {sorted(work)}"
    return work.pop()


def resume_summary(trace, queued, starts, first, submitted, missing, *, pauses=PAUSES):
    """Measure five holds, including the hold of the last warm-up scene."""
    held = {step: [] for step in pauses}
    unknown = set()
    for row in trace["drawables"]:
        i = int(-row["x"] / trace["scale"])
        if "presented" not in row:
            unknown.add(i)
        # An encode between enqueue and dispatch belongs to neither the
        # quiet interval nor the new scene. Exclude it from hold costs.
        if i in held and row["encoded"] < queued[i+1]:
            held[i].append(row)

    summaries = []
    for step in range(1, 144):
        gap = queued[step+1] - starts[step]
        if step not in pauses:
            assert gap < min(pauses.values())-2, f"Unexpected pause after step {step}"
            continue
        target = pauses[step]
        assert target-2 <= gap <= target+90, f"Wrong pause after step {step}"
        burst = range(step+1, step+25)
        visible = next((i for i in burst if i in first), None)
        elapsed = first[visible]["presented"] - queued[step+1] if visible else None
        unseen = {i for i in burst if i in submitted and i in missing}
        repeats = held[step][1:]
        summaries.append(dict(
            held_step=step, requested_ms=target, actual_ms=round(gap, 3),
            first_visible_step=visible, first_visible_ms=round(elapsed, 3) if visible else None,
            unsubmitted_steps=sorted(set(burst) - submitted),
            skipped_steps=sorted(unseen - unknown), unknown_steps=sorted(unseen & unknown),
            held_repeats=len(repeats), held_repeat_gpu_ms=round(sum(r["gpu_ms"] for r in repeats), 3)))
    return summaries


def measure(trace, width, mode, hz, *, resumes=False, ordered=False):
    """Count every submission, but time only the first presentation of each distinct update."""
    assert (width, mode) in WINDOWS and hz in (60, 120)
    assert "metal_link" not in trace, "Unexpected display driver"
    result = grade(trace, width, 24, mode, hz, wheel=True, record_failed_delivery=True)
    check_pacing(trace, "standard")
    if ordered:
        # The ordered path accepts every wake on the existing display queue.
        # It must not switch to AppKit layer callbacks or recreate the link.
        layer = trace.get("layer")
        expected = dict(requests=144, callbacks=0, created=0, dropped=0, live_start=1, live_end=1)
        assert layer == expected and all(type(v) is int for v in layer.values()), "Expected ordered input"
        result["layer"] = layer
    else:
        assert "layer" not in trace, "Unexpected input hint"
    starts = {i: t for i, t, _ in trace["updates"]}
    wheels = trace["wheel_queued"]
    assert [i for i, _ in wheels] == list(starts), "Missing or reordered wheel events"
    for i, t in wheels:
        assert timestamp(t) and t <= starts[i] and (i == 1 or starts[i-1] < t), "Invalid wheel timing"
    assert trace["end"] - starts[144] >= 2490, "Incomplete post-input idle window"

    lenses, copies, pixels = workload(trace)
    first, submitted = {}, set()
    warmup, repeats, endpoint = {}, [], []
    last = total_gpu = 0
    for row in trace["drawables"]:
        assert row.get("transaction") is False, "Unexpected transaction presentation"
        assert not {"link_tick", "link_target", "link_deadline", "policy"}.intersection(row), "Unexpected probe"
        i = int(-row["x"] / trace["scale"])
        assert last <= row["encoded"] and (i == 144 or row["encoded"] < starts[i+1]), "Reordered submission"
        last = row["encoded"]
        if i <= 24:
            warmup.setdefault(i, []).append(row.get("presented"))
            continue
        total_gpu += row["gpu_ms"]
        if i in submitted:
            repeats.append(row)
        submitted.add(i)
        if i == 144:
            endpoint.append(row)
        if row.get("presented") and (i not in first or row["presented"] < first[i]["presented"]):
            first[i] = row

    measured = range(25, 145)
    queued = dict(wheels)
    missing = sorted(set(measured) - first.keys())
    assert len(missing) == result["unsubmitted"] + result["unseen"]
    # A missing callback, even during warmup, can conceal an out-of-order presentation.
    unknown = sum("presented" not in row for row in trace["drawables"])
    if unknown:
        result["order_valid"] = False
        for key in ("presented", "estimated_missed_slots", "delivered_hz", "latency_median_ms",
                    "latency_p95_ms", "over_budget", "interval_p95_ms", "longest_interval_ms"):
            result[key] = None
    if not result["order_valid"]:
        first.clear()
    complete = result["order_valid"] and not missing
    result.update(warmup_metrics(warmup, first, queued[1], result["order_valid"], complete))
    if resumes:
        # Planned gaps would dominate measurements of continuous throughput.
        for key in ("estimated_missed_slots", "delivered_hz", "update_hz",
                    "interval_p95_ms", "longest_interval_ms"):
            del result[key]
        result["resumes"] = resume_summary(trace, queued, starts, first, submitted, missing)
    else:
        assert all(queued[i+1]-starts[i] < min(PAUSES.values())-2 for i in range(1, 144)), \
            "Use --resumes for the five-pause experiment"

    def visible_p95(duration):
        return p95([duration(i, row) for i, row in first.items()]) if first else None

    # A repeat may be the first drawable to reach the screen. Count only
    # encodes strictly after that timestamp as work on an already visible image.
    tail = None
    if 144 in first:
        tail = [r for r in endpoint if r["encoded"] > first[144]["presented"]]
    return dict(**result, lenses=lenses, copies=copies, pixels_per_draw=pixels,
                submitted=len(submitted), missing_updates=missing, last_presented=max(first, default=None),
                all_missing_callbacks=unknown, delivery_complete=complete,
                within_budget=complete and not result["idle_submissions"] and not misses_latency(result),
                repeated=len(repeats), endpoint_repeats=max(0, len(endpoint)-1),
                repeated_gpu_ms=round(sum(r["gpu_ms"] for r in repeats), 3),
                total_gpu_ms=round(total_gpu, 3),
                post_display_repeats=len(tail) if tail is not None else None,
                post_display_gpu_ms=round(sum(r["gpu_ms"] for r in tail), 3) if tail is not None else None,
                last_encode_after_handler_ms=round(last-starts[144], 3) if endpoint else None,
                queue_to_handler_p95_ms=p95([starts[i]-queued[i] for i in measured]),
                queue_to_screen_p95_ms=visible_p95(lambda i, r: r["presented"]-queued[i]),
                update_to_encode_p95_ms=visible_p95(lambda i, r: r["encoded"]-starts[i]),
                drawable_wait_p95_ms=visible_p95(lambda i, r: r["drawable_wait_ms"]),
                encoded_to_gpu_p95_ms=visible_p95(lambda i, r: r["gpu_start"]-r["encoded"]),
                first_gpu_p95_ms=visible_p95(lambda i, r: r["gpu_ms"]),
                post_gpu_p95_ms=visible_p95(lambda i, r: r["presented"]-r["gpu_end"]))


def verify(root, *, resumes=False, ordered=False):
    report = verify_runs(root, sequence, partial(measure, resumes=resumes, ordered=ordered))
    sizes = {}
    for row in report["runs"]:
        key, size = (row["width"], row["mode"]), row["pixels_per_draw"]
        assert sizes.setdefault(key, size) == size, "Backdrop transfer changed between builds"
    return report


def main():
    report = run_study(__doc__, sequence, capture_run, verify, experiments=[
        ("--resumes", partial(capture_run, holds=True), partial(verify, resumes=True),
         "five planned idle gaps with standard input"),
        ("--ordered-resumes", partial(capture_run, holds=True, ordered=True), partial(verify, resumes=True, ordered=True),
         "five planned idle gaps with the ordered input hint")
    ])
    for hz in (120, 60):
        for build in ("before", "after"):
            rows = [r for r in report["runs"] if r["target_hz"] == hz and r["build"] == build]
            tails = [r for r in rows if r["post_display_repeats"] is not None]
            print(f"{hz} Hz {build} · {sum(r['delivery_complete'] for r in rows)}/{len(rows)} complete · "
                  f"{sum(r['post_display_repeats'] for r in tails)} post-display repeats in {len(tails)} "
                  f"timed endpoints · {sum(r['post_display_gpu_ms'] for r in tails):.1f} ms GPU · "
                  f"{sum(r['within_budget'] for r in rows)}/{len(rows)} within budget")
            if "resumes" in rows[0]:
                holds = [r["resumes"][-1] for r in rows]
                first = sum(h["first_visible_step"] == h["held_step"] + 1 for h in holds)
                times = [h["first_visible_ms"] for h in holds if h["first_visible_ms"] is not None]
                latency = f"{median(times):.2f} ms" if times else "unavailable"
                print(f"  {holds[0]['requested_ms']} ms hold · {first}/{len(holds)} first steps shown · "
                      f"median first change {latency} across {len(times)} timed returns · "
                      f"{sum(h['held_repeats'] for h in holds)} repeats · "
                      f"{sum(h['held_repeat_gpu_ms'] for h in holds):.2f} ms GPU")


if __name__ == "__main__":
    main()
