"""Measure Metal path uploads and texture storage under the ordered wheel study."""
import math
from statistics import median

from ordered_wheel import capture_run, measure, sequence
from paired_frames import run_study, verify_runs


def score(trace, width, mode, hz):
    row = measure(trace, width, mode, hz)
    samples = [d for d in trace["drawables"] if -d["x"] / trace["scale"] > 24]
    fields = ("paths", "path_vertices", "resolve_bytes", "msaa_bytes", "msaa_storage")
    work = {tuple(d[k] for k in fields) for d in samples}
    assert len(work) == 1, "Path geometry or textures changed within a trial"
    paths, vertices, color, msaa, storage = work.pop()
    assert all(type(n) is int for n in (paths, vertices, color, msaa, storage))
    assert 0 < paths <= 93 and vertices >= paths * 3
    assert color >= width * (width * 9 // 16) * 4
    assert (storage == 2 and msaa > 0) or (storage == 3 and msaa == 0), "Inconsistent MSAA storage"
    times = [d["path_encode_ms"] for d in samples]
    starts = {i: t for i, t, _ in trace["updates"]}
    for d, duration in zip(samples, times):
        elapsed = d["encoded"] - starts[-d["x"] / trace["scale"]]
        assert type(duration) in (int, float) and math.isfinite(duration) and 0 < duration <= elapsed
    return dict(**row, paths=paths, vertices=vertices, resolve_bytes=color, msaa_bytes=msaa,
                msaa_storage=storage, path_encode_median_ms=round(median(times), 4))


def verify(root, *, tile_only=False):
    report = verify_runs(root, sequence, score)
    geometry, sizes, work = set(), {}, {}
    modes = {"before": 3, "after": 3} if tile_only else {"before": 2}
    private_bytes = {}
    for row in report["runs"]:
        width = row["width"]
        geometry.add((row["paths"], row["vertices"]))
        assert sizes.setdefault(width, row["resolve_bytes"]) == row["resolve_bytes"]
        key = (width, row["mode"])
        assert work.setdefault(key, row["pixels_per_draw"]) == row["pixels_per_draw"]
        storage = row["msaa_storage"]
        assert modes.setdefault(row["build"], storage) == storage, "Storage changed within a build"
        if storage == 2:
            assert private_bytes.setdefault(width, row["msaa_bytes"]) == row["msaa_bytes"]
    assert len(geometry) == 1, "Expected the same chart at both viewport sizes"
    return report


if __name__ == "__main__":
    report = run_study(__doc__, sequence, capture_run, verify)
    for hz in (60, 120):
        for build in ("before", "after"):
            rows = [r for r in report["runs"] if r["target_hz"] == hz and r["build"] == build]
            print(hz, build, "presented", sum(r["presented"] for r in rows),
                  "idle", sum(r["idle_submissions"] for r in rows))
            for key in ("path_encode_median_ms", "first_gpu_p95_ms",
                        "latency_p95_ms", "queue_to_screen_p95_ms"):
                print(key, round(median(r[key] for r in rows), 4))
