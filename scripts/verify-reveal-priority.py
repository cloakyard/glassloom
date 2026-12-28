"""Compare the recorded startup gestures using both pixels and queue calls."""
import argparse
import json
from pathlib import Path
import runpy
from statistics import median

study = runpy.run_path(str(Path(__file__).with_name("verify-clear-timing.py")))


def median_bounds(intervals):
    return tuple(round(median(column), 2) for column in zip(*intervals, strict=True))


def grade(root):
    rows = {}
    for version in ("before", "after"):
        worker, probe, settle, wait = [], [], [], []
        feedback = {name: [] for name in ("wayland", "x11")}
        overlaps = 0
        strips = 0
        for action, mode in (("dismiss", "dismiss"), ("interrupt", "after")):
            for theme in study["THEMES"]:
                for engine in study["LINUX"]:
                    path = root/version/action/theme/engine
                    result = study["grade"](path, theme, engine, interrupt=mode)
                    strips += len(json.loads((path/"timing.json").read_text())["samples_ms"])
                    trace = result["submission"]
                    worker.append(result["worker_submit_ms"])
                    probe.append(trace["probe_ms"])
                    if trace["yield_ms"]:
                        assert version == "after", "control build yielded"
                        wait.append(trace["yield_ms"])
                    overlaps += trace["overlap_ms"] > 0
                    first, second = result["events"][:2]
                    if action == "interrupt":
                        settle.append(first["quarter_ms"])
                        change = first["retarget_ms"]
                    else:
                        change = second["stable_ms"]
                    feedback[engine.split("-")[0]].append(change)
        rows[version] = dict(windows=len(worker), strips=strips, overlaps=overlaps, waits=len(wait),
                             worker_ms=round(median(worker), 2), probe_ms=round(median(probe), 2),
                             quarter_ms=median_bounds(settle),
                             feedback_ms={k: median_bounds(v) for k, v in feedback.items()})
    # These checks describe the archived trial. Live timing depends on
    # compositor scheduling. Never discard an input that lost the race.
    assert rows["before"]["overlaps"] > 0 and rows["after"]["waits"] > 0
    assert rows["after"]["overlaps"] == 0, "worker blocked a follow-up frame"
    assert rows["after"]["feedback_ms"]["wayland"][1] < rows["before"]["feedback_ms"]["wayland"][0]
    assert rows["after"]["quarter_ms"][1] < rows["before"]["quarter_ms"][0]
    return rows


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    for version, summary in grade(cli.parse_args().root).items():
        print(version, summary)
