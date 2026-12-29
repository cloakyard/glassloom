"""Reproduce two rejected alternating Metal studies without admitting either to the release gate."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path

from frame_study import check_pacing, environment, grade
from paired_frames import receipt
from startup_frames import measure, sequence, summarize


ROOT = Path(__file__).resolve().parents[1] / "evidence/performance/metal/startup-grace"
PROBES = {
    "before": "7e24dceca83298a93eb70519efbd748653981d2ec1a92d4b06c128d7c6f3eb88",
    "after": "3985c60b345dd13302c4a825b9a9b92f2d998c5c939e35614580523b1f005684",
}
UNSUBMITTED = {
    ("alternating-1", "after", "forward-1920-independent-120.json"): [1],
    ("alternating-2", "after", "reverse-1920-opaque-120.json"): [1],
}


def inspect(trace, width, mode, hz, build):
    # Check every drawable, including those after the warmup failure that stops
    # the usual grader. Do not synthesize, replace or omit any update.
    stats = grade(trace, width, 24, mode, hz)
    check_pacing(trace, "standard")
    assert stats["presented"] == stats["over_budget"] == 120 and not stats["idle_submissions"]
    assert not {"metal_link", "layer"}.intersection(trace)
    assert trace.get("display_start", False) is False
    starts = {i: t for i, t, _ in trace["updates"]}
    opened = trace["window_open_ms"]
    assert math.isfinite(opened) and opened < 0
    steps, work = Counter(), set()
    previous = -1
    for draw in trace["drawables"]:
        assert draw["transaction"] is False, "Unexpected transaction"
        assert "presented" in draw and draw["presented"] > 0, "Missing callback or skipped draw"
        assert not {"link_tick", "link_target", "link_deadline", "policy"}.intersection(draw)
        assert type(draw["scheduler_receipt"]) is bool and draw["schedule_has_input"] is False
        step = int(-draw["x"] / trace["scale"])
        assert step == 144 or draw["encoded"] < starts[step + 1]
        age = draw["schedule_elapsed_ns"]
        assert type(age) is int and age > previous
        assert starts[step] - .25 <= opened + age / 1e6 <= draw["encoded"] + .25
        previous = age
        if steps[step]:
            assert age < 1_000_000_000 and draw["scheduler_receipt"]
            branch = "repeat_idle"
        elif age < 900_000_000:
            branch = "animation_eligible"
        elif build == "after" and age < 950_000_000:
            branch = "short_animation"
        elif age < 1_000_000_000:
            branch = "retry_reserve"
        else:
            branch = "ordinary"
        assert draw["schedule"] == branch, "Unexpected startup decision"
        steps[step] += 1
        work.add((draw["lenses"], draw["copies"], draw["copied_pixels"]))
    assert len(work) == 1
    assert any(d["schedule"] == "short_animation" for d in trace["drawables"]) == (build == "after")
    return sorted(starts.keys() - steps.keys()), work.pop(), stats["presented"]


def verify(root):
    conditions, workloads, failures = None, {}, {}
    summary, measured = {}, 0
    for attempt in ("alternating-1", "alternating-2"):
        for build, digest in PROBES.items():
            folder = root / attempt / build
            manifest = json.loads((folder / "captures.json").read_text())
            rows = []
            for item, (name, _, width, mode, hz) in zip(manifest, sequence(), strict=True):
                path = folder / name
                assert item == receipt(path, digest), f"Changed manifest, trace or launch order at {path}"
                trace = json.loads(path.read_text())
                conditions = conditions or environment(trace)
                assert conditions == environment(trace) and trace["max_hz"] == 120
                missing, work, presented = inspect(trace, width, mode, hz, build)
                measured += presented
                assert workloads.setdefault((width, mode), work) == work, "Different draw workload"
                key = attempt, build, name
                assert missing == UNSUBMITTED.get(key, []), f"Unexpected delivery at {path}"
                if missing:
                    # Both recordings must still fail the unchanged production check.
                    try:
                        measure(trace, width, mode, hz)
                    except AssertionError as error:
                        if str(error) != "Missing warmup positions: [1]":
                            raise
                    else:
                        raise AssertionError(f"Strict grader accepted missing warmup at {path}")
                    failures[key] = missing
                else:
                    row = measure(trace, width, mode, hz)
                    if hz == 60:
                        rows.append(row)
            assert len(rows) == 6
            summary[attempt, build] = summarize(rows)
    assert failures == UNSUBMITTED and measured == 5760
    return failures, summary, measured


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    if not __debug__:
        parser.error("Run without -O to verify evidence")
    parser.add_argument("root", type=Path, nargs="?", default=ROOT)
    failures, summary, measured = verify(parser.parse_args().root)
    for key, steps in failures.items():
        print("Rejected", "/".join(key), "unsubmitted warmup", steps)
    for (attempt, build), row in summary.items():
        print(attempt, build, "60 Hz", json.dumps(row, sort_keys=True))
    print(f"Verified two rejected attempts. All {measured:,} measured positions exceeded one interval.")
