"""Compare ordered Metal input, including the last scene and its speculative redraws."""
from pathlib import Path
import runpy
from statistics import median

from frame_study import capture_case, misses_latency, p95
from paired_frames import paired_cases, run_study, verify_runs

check = runpy.run_path(str(Path(__file__).with_name("check-layer-reuse.py")))["measure"]


def sequence():
    return paired_cases([(width, mode, hz) for width in (1920, 3840)
                         for mode in ("independent", "shared") for hz in (60, 120)])


def measure(trace, width, mode, hz):
    """Separate GPU costs of redraws from timings of first visible updates."""
    result = check(trace, hz, ordered=True, width=width, mode=mode)
    starts = {i: t for i, t, _ in trace["updates"]}
    encoded, displayed = set(), {}
    repeats = []
    for row in trace["drawables"]:
        i = -row["x"] / trace["scale"]
        if i <= 24:
            continue
        if i in encoded:
            repeats.append((i, row))
        encoded.add(i)
        if row["presented"] and (i not in displayed or row["presented"] < displayed[i]["presented"]):
            displayed[i] = row

    assert len(displayed) == len(encoded) == result["updates"]
    assert len(repeats) == result["submissions"] - len(encoded)
    visible = displayed.values()
    return dict(**result, lenses=next(iter(visible))["lenses"],
                repeated=len(repeats), endpoint_repeats=sum(i == 144 for i, _ in repeats),
                repeated_gpu_ms=round(sum(row["gpu_ms"] for _, row in repeats), 3),
                total_gpu_ms=round(sum(row["gpu_ms"] for row in trace["drawables"]
                                       if -row["x"]/trace["scale"] > 24), 3),
                update_to_encode_p95_ms=p95([row["encoded"]-starts[i] for i, row in displayed.items()]),
                drawable_wait_p95_ms=p95([r["drawable_wait_ms"] for r in visible]),
                encoded_to_gpu_p95_ms=p95([r["gpu_start"]-r["encoded"] for r in visible]),
                first_gpu_p95_ms=p95([r["gpu_ms"] for r in visible]),
                post_gpu_p95_ms=p95([r["presented"]-r["gpu_end"] for r in visible]))


def capture_run(path, binary, width, mode, hz):
    capture_case(path, binary, width, 24, mode, hz, wheel=True, layer="ordered")


def verify(root):
    report = verify_runs(root, sequence, measure)
    shapes = {}
    for run in report["runs"]:
        key = run["width"], run["mode"]
        assert shapes.setdefault(key, run["pixels_per_draw"]) == run["pixels_per_draw"], "Changed work"
    return report


def main():
    report = run_study(__doc__, sequence, capture_run, verify)
    for hz in (60, 120):
        for build in ("before", "after"):
            rows = [r for r in report["runs"] if r["target_hz"] == hz and r["build"] == build]
            print(f"{hz} Hz {build} · {sum(r['presented'] for r in rows)} distinct updates · "
                  f"{sum(r['repeated'] for r in rows)} repeats · "
                  f"{sum(r['repeated_gpu_ms'] for r in rows):.1f} ms repeat GPU time · "
                  f"{median(r['latency_p95_ms'] for r in rows):.3f} ms median p95 · "
                  f"{sum(not misses_latency(r) for r in rows)}/{len(rows)} within budget")


if __name__ == "__main__":
    main()
