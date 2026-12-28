"""Separate drawable acquisition, GPU completion and presentation at each input rate."""
import argparse
import json
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "travel"))
from check import p95, sequence, verify


def stages(trace, hz):
    first = {}
    for row in trace["drawables"]:
        step = int(-row["x"] / trace["scale"])
        if row["presented"] and (step not in first or first[step]["presented"] > row["presented"]):
            first[step] = row
    queued = [(step, t) for step, t in trace["wheel_queued"] if step > 24]
    assert len(queued) == 120
    wait = [first[i]["drawable_wait_ms"] for i, _ in queued]
    complete = [first[i]["gpu_end"] - t for i, t in queued]
    present = [first[i]["presented"] - first[i]["gpu_end"] for i, _ in queued]
    total = [first[i]["presented"] - t for i, t in queued]
    return (p95(wait), p95(complete), p95(present), p95(total),
            sum(t > 1000 / hz for t in complete), sum(t > 1000 / hz for t in present))


def table():
    groups = {}
    for folder in ("first", "repeat"):
        root = HERE / folder
        report = verify(root, radial=True)
        assert report == json.loads((root / "results.json").read_text())
        for run, (file, _, width, _, hz, build) in zip(report["runs"], sequence(), strict=True):
            row = stages(json.loads((root / file).read_text()), hz)
            assert row[2:4] == (run["post_gpu_p95_ms"], run["queue_to_screen_p95_ms"])
            groups.setdefault((width, hz, build), []).append(row)
    lines = ["| Width | Hz | Build | Drawable wait | Enqueue to GPU end | GPU end to screen | Enqueue to screen | Late GPU end | Long presentation wait |",
             "| ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for width, hz, build in sorted(groups, key=lambda key: (key[0], key[1], key[2] == "after")):
        trials = groups[width, hz, build]
        assert len(trials) == 4
        values = [f"{median(col):.2f}" if i < 4 else str(sum(col))
                  for i, col in enumerate(zip(*trials, strict=True))]
        lines.append(f"| {width} | {hz} | {build} | " + " | ".join(values) + " |")
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    result = table()
    if args.check_recorded:
        assert result in (HERE / "README.md").read_text()
    print(result)
