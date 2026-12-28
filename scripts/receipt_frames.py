"""Compare scheduler callbacks and real Metal delivery during continuous animation."""
from statistics import median

from animation_frames import capture_run, measure, sequence
from frame_study import misses_latency
from paired_frames import run_study, verify_runs


def measure_handlers(trace, width, mode, hz):
    row = measure(trace, width, mode, hz)
    handlers = set()
    warm = active = duplicates = 0
    for draw in trace["drawables"]:
        installed = draw.get("scheduler_receipt")
        assert type(installed) is bool, "Missing scheduler receipt instrumentation"
        if not installed:
            continue
        step = int(-draw["x"] / trace["scale"])
        if step in handlers:
            duplicates += 1
        handlers.add(step)
        if step <= 24:
            warm += 1
        else:
            active += 1
    return dict(**row, warmup_handlers=warm, measured_handlers=active,
                repeat_handlers=duplicates, tracked_positions=len(handlers))


def verify(root):
    report = verify_runs(root, sequence, measure_handlers)
    runs = report["runs"]
    for a, b in zip(runs[::2], runs[1::2], strict=True):
        old, new = (a, b) if a["build"] == "before" else (b, a)
        assert old["pixels_per_draw"] == new["pixels_per_draw"], "Transfer size changed"
        assert old["tracked_positions"] and new["tracked_positions"], "No presentation tracking"
        if old["target_hz"] == 120:
            def requested(row):
                return row["warmup_handlers"] + row["measured_handlers"]
            assert requested(new) < requested(old), "No callbacks saved at full rate"
            assert new["warmup_repeats"] + new["repeats"] <= old["warmup_repeats"] + old["repeats"], (
                "More full-rate submissions")
    return report


if __name__ == "__main__":
    rows = run_study(__doc__, sequence, capture_run, verify)["runs"]
    for hz in (60, 120):
        for build in ("before", "after"):
            group = [r for r in rows if r["target_hz"] == hz and r["build"] == build]
            print(f"{hz} Hz {build} · {sum(r['warmup_handlers'] for r in group)} warmup handlers · "
                  f"{sum(r['measured_handlers'] for r in group)} measured handlers · "
                  f"{sum(r['warmup_repeats'] + r['repeats'] for r in group)} extra submissions · "
                  f"median p95 {median(r['latency_p95_ms'] for r in group):.2f} ms · "
                  f"{sum(not misses_latency(r) for r in group)}/{len(group)} within budget")
