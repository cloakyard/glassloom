"""Compare the Windows timer that stayed at zero with repeated, completed stepped timers."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np
from fixture import read_rgb

SCRIPTS = Path(__file__).resolve().parent
WINDOWS = SCRIPTS.parent / "evidence/interaction/indicators/windows"
width = runpy.run_path(str(SCRIPTS / "verify-timed.py"))["width"]


def result(folder, stage):
    with np.load(folder / (stage + ".npz"), allow_pickle=False) as data:
        times = data["ms"]
        assert np.all(np.diff(times) > 0) and np.ptp(times) > 3000
        widths = width(data["bar"][:, 4], 1)
    states = json.loads((folder / "observations.json").read_text())["states"]
    row, = [r for r in states if r["state"] == stage]
    control, = [n for n in row["automation"]["controls"] if n["name"] == "Download" and n["role"] == "ProgressBar"]
    assert row["dpi"] == 96 and row["title"] == "Glass indicators" and row["windows"] == 1
    track = width(read_rgb(folder, stage)[70, 60:300], 1)
    assert control["range"]["readOnly"] and track == widths[-1]
    ordered = widths[times >= 100]
    return dict(samples=len(times), durationMs=round(float(np.ptp(times))),
                successiveWidthsPt=ordered[np.r_[True, np.diff(ordered) != 0]].tolist(),
                finalReadOnlyValue=control["range"]["value"])


def compare():
    before = {theme: result(WINDOWS / "stalled-timer" / theme, "stepped") for theme in ("light", "dark")}
    for run in before.values():
        assert run["successiveWidthsPt"] == [4] and run["finalReadOnlyValue"] == 0, run
    after = {}
    for theme in ("light", "dark"):
        runs = [result(WINDOWS / theme / "timed", stage) for stage in ("stepped", "stepped-again", "stepped-third")]
        for r in runs:
            assert r["successiveWidthsPt"] == [4, 59, 119, 179, 239] and r["finalReadOnlyValue"] == 1, r
        after[theme] = runs
    return dict(before=before, after=after)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    data = compare()
    path = WINDOWS / "timer-wake.json"
    if args.check_recorded:
        assert json.loads(path.read_text()) == data, path
    else:
        path.write_text(json.dumps(data, indent=2) + "\n")
    print("Reproduced both stalled timers and all six completed repeats.")
