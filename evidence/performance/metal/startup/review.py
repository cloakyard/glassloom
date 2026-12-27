"""Check both ordered-input studies and export the first presentation of each update."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
import ordered_depth
import ordered_wheel
from frame_study import p95


def samples(trace, row):
    first = {}
    queued = dict(trace["wheel_queued"])
    started = {i: t for i, t, _ in trace["updates"]}
    for draw in trace["drawables"]:
        i = -draw["x"] / trace["scale"]
        if draw["presented"] and (i not in first or draw["presented"] < first[i]["presented"]):
            first[i] = draw
    points = []
    for i in range(25, 145):
        if i not in first:
            points.append(None)
            continue
        draw = first[i]
        # Store boundaries relative to enqueue. Subtracting adjacent
        # boundaries yields mutually exclusive intervals for this update.
        times = [started[i], draw["encoded"], draw["gpu_start"], draw["gpu_end"], draw["presented"]]
        assert sorted(times) == times and queued[i] <= times[0]
        points.append([t - queued[i] for t in times])
    visible = [p for p in points if p]
    assert len(visible) == row["presented"]
    assert p95([p[-1] for p in visible]) == row["queue_to_screen_p95_ms"]
    assert p95([p[-1] - p[0] for p in visible]) == row["latency_p95_ms"]
    assert p95([p[-1] - p[-2] for p in visible]) == row["post_gpu_p95_ms"]
    return [[round(t, 5) for t in p] if p else None for p in points]


def collect(folder, report, cases):
    assert json.loads((folder / "results.json").read_text()) == report
    data = {}
    for row, (name, *_) in zip(report["runs"], cases, strict=True):
        trace = json.loads((folder / name).read_text())
        data[Path(name).stem] = dict(**row, samples=samples(trace, row))
    return data


def build():
    product = HERE / "product"
    earlier = ordered_depth.verify(HERE, startup=True)
    release = ordered_wheel.verify(product)
    assert earlier["conditions"] == release["conditions"]
    assert {r["policy"] for r in earlier["runs"] if not r["delivery_complete"]} == {"unsynced"}
    data = dict(diagnostic=collect(HERE, earlier, ordered_depth.startup_sequence()),
                product=collect(product, release, ordered_wheel.sequence()))
    output = ROOT / "target/frame-delivery.html"
    output.parent.mkdir(exist_ok=True)
    payload = json.dumps(data, allow_nan=False, separators=(",", ":"))
    output.write_text((HERE / "review.html").read_text().replace("TRACE_DATA", payload))
    print(output)


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run with assertions enabled")
    build()
