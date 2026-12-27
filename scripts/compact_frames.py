"""Compare two geometry layouts with unchanged memoryless Metal path storage."""
from statistics import median

from ordered_wheel import capture_run, sequence
from paired_frames import run_study
from path_frames import verify as verify_chart


def verify(root):
    report = verify_chart(root, tile_only=True)
    for row in report["runs"]:
        assert (row["paths"], row["vertices"]) == (68, 40188), "Expected the clipped chart"
    return report


if __name__ == "__main__":
    report = run_study(__doc__, sequence, capture_run, verify)
    for hz in (60, 120):
        pairs = {}
        for row in report["runs"]:
            if row["target_hz"] == hz:
                key = row["width"], row["mode"], row["order"]
                pairs.setdefault(key, {})[row["build"]] = row
        for measure in ("path_encode_median_ms", "first_gpu_p95_ms", "queue_to_screen_p95_ms",
                        "post_gpu_p95_ms", "latency_p95_ms"):
            before, after = zip(*((r["before"][measure], r["after"][measure]) for r in pairs.values()))
            improved = sum(b < a for a, b in zip(before, after))
            print(f"{hz} Hz · {measure} · {median(before):.4f} → {median(after):.4f} · "
                  f"{improved}/{len(pairs)} faster")
