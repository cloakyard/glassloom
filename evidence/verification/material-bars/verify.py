"""Check each stripe and both edges of a material transition at the original sample scale."""
import argparse
import json
from pathlib import Path
import runpy
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "scripts"))
CHART = runpy.run_path(str(HERE.parents[2] / "scripts/verify-material-contrast.py"))
SWEEP = runpy.run_path(str(HERE.with_name("material-split") / "verify.py"))
ROWS = CHART["ROWS"]
ARCHIVE, FINISH = CHART["ARCHIVE"], CHART["FINISH"]
DEEP = HERE.with_name("material-deep")
read = CHART["read"]
LAYOUTS = ("normal", "shift")
WEIGHTS = ("ultraThin", "thin", "regular", "thick", "ultraThick")


def local_response(frame, scale, phase, *, moving=False):
    """Signed stripe contrast at six fixed x positions, after removing the local linear trend."""
    assert frame.shape == (480 * scale, 640 * scale, 3)
    x = np.arange(64 * scale) // scale
    expected = np.where(((x + phase) // 8) % 2, 16, 255)
    # The chart atlas keeps y=2..6, the phase atlas only y=0. Check
    # every bare column to catch one-pixel slips before sampling the glass.
    line = frame[0 if moving else 4 * scale, 536 * scale:600 * scale]
    assert np.all(abs(line.astype(int) - expected[:, None]) <= 2), ("bar registration", phase)
    stripes = SWEEP["probe"]["stripe_pixels"](frame, scale)
    blocks = stripes.reshape(len(ROWS), 16 * scale, 8, 8 * scale, 3)
    core = blocks[:, :, :, 2 * scale:6 * scale].mean((1, 3, 4))
    # Use two neighboring cores as the estimated background. Leave the
    # end cores as guards, never extrapolate outside the measured strip.
    return core[:, 1:-1] - (core[:, :-2] + core[:, 2:]) / 2


def transition(strips):
    """Keep leading/trailing shoulders and midpoint, even when both edges drift together."""
    crossings = []
    for line in strips.mean(1) @ [0.2126, 0.7152, 0.0722]:
        left, right = line[:16].mean(), line[190:206].mean()
        assert abs(right - left) > 5, "missing transition"
        curve = (line[:206] - left) / (right - left)
        coords = []
        for level in (0.1, 0.5, 0.9):
            hits = np.flatnonzero(curve >= level)
            assert len(hits) and 0 < hits[0] < 205, "missing crossing"
            i = hits[0]
            # Sample centers begin at x=40.5 pt. Report offsets from x=160.
            coords.append(40.5 + i - 1 + (level - curve[i - 1]) / (curve[i] - curve[i - 1]) - 160)
        crossings.append(coords)
    points = np.asarray(crossings)
    np.testing.assert_allclose(points[:, 2] - points[:, 0], CHART["edge_widths"](strips), atol=1e-9)
    return points


def measure(image, scale, step):
    phase = 8 if step == "shift" else 0
    sign = np.tile([-1, 1], 3) * (-1 if phase else 1)
    bars = local_response(image, scale, phase) * sign
    edge = transition(CHART["scan"](image))
    return dict(bars=bars, widthPt=edge[:, 2] - edge[:, 0], midpointPt=edge[:, 1],
                leftPt=edge[:, 0], rightPt=edge[:, 2])


def encode(values):
    return {k: v.round(4).tolist() for k, v in values.items()}


def charts(root, native):
    """Link each measurement back to the prior chart score and its exact input step."""
    old = read(root / "results.json")
    if root == FINISH / "live":
        cases = [(key, root / "web" / key, int(key[-1]), score) for key, score in old["runs"].items()]
    else:
        cases = [(k, root / k, 2 if k == "mac" else 1, old[k]) for k in ("mac", "ubuntu", "windows")]
        cases += [(k, root / "web" / k, score["host"]["scale"], score)
                  for k, score in old["web"].items() if score["host"]["surface"] != "Opaque"]
    for name, folder, scale, score in cases:
        for theme in CHART["THEMES"]:
            src = folder / theme if name == "mac" else folder
            states = read(src / "states.json")
            records = {r["step"]: r for r in states}
            assert len(records) == len(states)
            for state in LAYOUTS:
                key = state if name == "mac" else f"{theme}-{state}"
                frame = CHART["frame"](src, records[key], scale)
                recorded = dict(score[theme][state])
                recorded.pop("inkContrast", None)
                assert CHART["live_errors"](frame, native[theme][state]) == recorded, (name, key)
                yield (name, theme, state), measure(frame, scale, state)


def hardware():
    """Compare stationary and moving bars from the same archived hardware run."""
    metadata = read(DEEP / "capture.json")
    assert (metadata["os"], metadata["build"]) == ("27.3.1", "26C91")
    cases, sweeps = {}, {}
    for run in metadata["observations"]:
        name, scale = run["name"], run["scale"]
        assert run["adapter"] == "hardware" and not run["device"]["isFallbackAdapter"]
        assert run["device"]["vendor"] == "apple"
        label = f"{name}-{scale}"
        assert label not in sweeps
        files = [f"{t}-{s}-{scale}" for t, s in SWEEP["probe"]["CHARTS"]]
        frames = SWEEP["chart_rows"](DEEP, None, label, None, scale, files)
        for (theme, state), frame in zip(SWEEP["probe"]["CHARTS"], frames[:4], strict=True):
            cases[label, theme, state] = measure(frame, scale, state)
        original = SWEEP["probe"]["stripe_pixels"](frames[2], scale)
        assert SWEEP["probe"]["CHARTS"][2] == ("dark", "normal")
        sequence = []
        for phase, frame in enumerate(SWEEP["atlas"](DEEP, None, label, None, scale, range(17), True)):
            if phase in (0, 16):
                np.testing.assert_array_equal(SWEEP["probe"]["stripe_pixels"](frame, scale), original)
            sequence.append(local_response(frame, scale, phase, moving=True))
        trace = np.stack(sequence)
        sweeps[label] = dict(range=np.ptp(trace, axis=0), peakStep=abs(np.diff(trace, axis=0)).max(axis=0))
    assert set(sweeps) == {"base-1", "base-2", "deep-1", "deep-2"}
    return cases, sweeps


def comparison(previous, current):
    first, last = np.stack(previous), np.stack(current)
    assert first.shape == last.shape and first.shape[1] == len(WEIGHTS)
    delta = (last - first).round(6)
    regression = (delta > 0).swapaxes(0, 1).reshape(len(WEIGHTS), -1).sum(axis=1)
    return dict(samples=int(delta.size), better=int((delta < 0).sum()), worse=int((delta > 0).sum()),
                tied=int((delta == 0).sum()), before=round(float(first.mean()), 4),
                after=round(float(last.mean()), 4), worstDelta=round(float(delta.max()), 4),
                worseByThickness=regression.tolist())


def compare(before, after, targets):
    assert before.keys() == after.keys()

    def errors(cases, metric):
        return [abs(cases[k][metric] - targets[k[1:]][metric]) for k in sorted(cases)]
    return {name: comparison(errors(before, name), errors(after, name)) for name in next(iter(before.values()))}


def verify():
    native = CHART["references"]()
    targets = {(t, s): measure(native[t][s], 2, s) for t in CHART["THEMES"] for s in LAYOUTS}
    previous = dict(charts(ARCHIVE, native))
    finish = dict(charts(FINISH, native))
    browsers = dict(charts(FINISH / "live", native))
    assert (len(previous), len(finish), len(browsers)) == (28, 28, 16)
    experiments, sweeps = hardware()

    def pair(variant):
        return {(k[-1], t, s): values for (k, t, s), values in experiments.items() if k.startswith(variant)}

    summary = dict(finish=compare(previous, finish, targets), deep=compare(pair("base"), pair("deep"), targets))
    summary["phase"] = {
        metric: comparison([sweeps["base-" + s][metric] for s in "12"],
                           [sweeps["deep-" + s][metric] for s in "12"])
        for metric in ("range", "peakStep")
    }
    # The two-phase desktop comparison covers every thickness. Preserve
    # individual gains and the experimental misses even if the means improve.
    for metric in ("bars", "widthPt"):
        assert summary["finish"][metric]["worse"] == 0
        assert summary["deep"][metric]["worseByThickness"][:4] == [0] * 4
        assert summary["deep"][metric]["worseByThickness"][4] > 0
    assert set(finish).isdisjoint(browsers)
    return dict(order=list(WEIGHTS), centersPt=list(range(548, 596, 8)), summary=summary,
                cycles={k: encode(v) for k, v in sorted(sweeps.items())},
                **{label: {"-".join(k): encode(case) for k, case in sorted(data.items())}
                   for label, data in [("swiftui", targets), ("previous", previous),
                                       ("finish", finish | browsers), ("experiment", experiments)]})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    if not __debug__:
        parser.error("Assertions must be enabled")
    args = parser.parse_args()
    result = verify()
    out = HERE / "results.json"
    if args.write:
        out.write_text(json.dumps(result, indent=2) + "\n")
    else:
        assert result == read(out), "Stale material bar scores"
    for label, measures in result["summary"].items():
        for name, scores in measures.items():
            print(label, name, scores)
