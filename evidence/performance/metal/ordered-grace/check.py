"""Replay moving glass with a pause or an experimental active refresh-rate request."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3]))
from evidence.performance.metal.travel import check as travel
from frame_study import capture_case
from paired_frames import run_study
from presentation_trace import inspect


def pause_ms(hz):
    return 420 if hz == 120 else 1500


def capture_pause(path, binary, width, mode, hz):
    assert mode == "independent"
    capture_case(path, binary, width, 24, "travel", hz, wheel=True,
                 layer="ordered", restart_ms=pause_ms(hz))


def verify(folder, *, hint=False):
    # Keep the same per-position transfer checks, warmups, and strict
    # presentation-order gate as the uninterrupted comparison.
    report = travel.verify(folder, same_plan=True)
    for name, _, _, _, hz, build in travel.sequence():
        trace = json.loads((folder / name).read_text())
        starts = {i: t for i, t, _ in trace["updates"]}
        wheels = dict(trace["wheel_queued"])
        frames = inspect(trace)
        if hint:
            assert "restart_ms" not in trace
            assert ("rate_hint" in trace) == (build == "after")
            if build == "after":
                request = trace["rate_hint"]
                assert request["hz"] == trace["max_hz"] == 120
                assert type(request["callbacks"]) is int and request["callbacks"] > 0
                assert starts[144] <= request["stopped"] < trace["end"] - 2490
                print(name, request["callbacks"], "rate callbacks")
        else:
            assert "rate_hint" not in trace
            delay = pause_ms(hz)
            assert trace["restart_ms"] == delay
            assert delay <= wheels[73] - starts[72] < delay + 100
            assert all(wheels[i] - starts[i-1] < 100 for i in range(2, 145) if i != 73)
            resumed = frames[72]
            assert resumed["step"] == 73
            print(name, "first after pause", resumed.get("queue_to_screen_ms", "missing"))
    return report


if __name__ == "__main__":
    result = run_study(__doc__, travel.sequence, capture_pause, verify, experiments=[
        ("--hint", travel.capture_current, lambda folder: verify(folder, hint=True),
         "Compare the standard build with an active refresh-rate request instead of pausing"),
    ])
    for row in result["summary"]:
        print(row)
