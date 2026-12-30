"""Isolate the sampling and finish changes in the experimental WebGPU material."""

import argparse
from pathlib import Path
import runpy

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
P = runpy.run_path(str(HERE.with_name("material-phases") / "verify.py"))
BAR = runpy.run_path(str(HERE.with_name("material-bars") / "verify.py"))
INK = runpy.run_path(str(ROOT / "scripts/verify-material-motion.py"))
CHART, SWEEP = BAR["CHART"], BAR["SWEEP"]
load, save, digest = P["load"], P["save"], P["digest"]
CASES = P["CASES"]
N = sum(2 * width + 1 for _, width in CASES)
NAMES = ("base", "sampling", "finish", "deep")
SCALES = (1, 2)
HELD_OUT = (22, 24, 25, 26)


def design(report):
    """Reject a filter paired with the wrong planner, finish, or physical adapter."""
    historical = load(P["HERE"] / "capture.json")
    P["validate"](historical)
    old = historical["web"]
    assert (report["os"], report["build"]) == (old["os"], old["build"])
    rows = report["observations"]
    runs = {(r["name"], r["scale"]): r for r in rows}
    assert len(runs) == len(rows) == 8
    assert set(runs) == {(n, s) for n in NAMES for s in SCALES}
    assert len({(r["browser"], r["gpu"]) for r in rows}) == 1
    for key, names in [("shader", ("base", "finish")), ("planner", ("base", "finish")),
                       ("finish", ("base", "sampling"))]:
        a, b = runs["base", 1][key], runs["deep", 1][key]
        assert a != b and len(bytes.fromhex(a)) == len(bytes.fromhex(b)) == 32
        for (name, _), row in runs.items():
            assert row[key] == (a if name in names else b), (key, name)
    for (name, scale), row in runs.items():
        assert row["adapter"] == "hardware" and "ANGLE Metal Renderer: Apple M" in row["gpu"]
        assert row["device"]["vendor"] == "apple" and row["device"]["isFallbackAdapter"] is False
        baseline = "deep" if name in ("deep", "sampling") else "base"
        prior, = [r for r in old["observations"] if r["name"] == baseline and r["scale"] == scale]
        for key in ("bounds", "footprints", "shader"):
            assert row[key] == prior[key], (name, key)
        if name in P["FILTERS"]:
            assert row["finish"] == prior["finish"]
    return runs


def sweep(folder, name, scale, raw):
    """One compact table for each variant and scale, with phase zero retained on return."""
    data = None
    if raw:
        source = raw / "hardware" / name
        data = []
        for theme, width in CASES:
            stem = "light-phase" if theme == "light" else "phase" if width == 8 else f"phase{width}"
            for phase in range(2 * width + 1):
                img = P["rgb"](source / f"{stem}-{scale}-{phase}.png")
                if phase == 0 and width == 8:
                    normal = P["rgb"](source / f"{theme}-normal-{scale}.png")
                    np.testing.assert_array_equal(img, normal[:, 512 * scale:])
                data.append(P["compress"](img, scale))
    # Both controls already have lossless archives. Compare against the new
    # captures while packing and bind their cell digests for subsequent replays.
    anchored = name in P["FILTERS"]
    if anchored:
        table = np.stack(data) if raw else None
    else:
        table = P["sheet"](folder / f"{name}-{scale}.png", data, scale, N)
    offset, traces = 0, {}
    prior = load(P["ARCHIVE"] / "results.json")
    for theme, width in CASES:
        length = 2 * width + 1
        part = None if table is None else table[offset:offset + length]
        if anchored:
            # Require both anchors to reproduce the earlier package at every measured cell.
            expected = (P["archived"](name, scale, width, prior) if theme == "dark"
                        else P["sheet"](P["HERE"] / f"light-{name}-{scale}.png", None, scale, length))
            if raw:
                np.testing.assert_array_equal(part, expected, err_msg=f"{name} drifted at {theme} {width}pt")
            else:
                part = expected
        traces[theme, width] = P["samples"](part, scale, width)
        offset += length
    assert offset == N
    return traces


def static(folder, name, scale, native, raw):
    cases = SWEEP["probe"]["CHARTS"]
    files = [f"{theme}-{state}-{scale}" for theme, state in cases]
    label = f"{name}-{scale}"
    frames = SWEEP["chart_rows"](folder, raw, label, Path("hardware") / name, scale, files)
    if name in P["FILTERS"]:
        old = SWEEP["chart_rows"](P["ARCHIVE"], None, label, None, scale, files)
        for fresh, previous in zip(frames, old, strict=True):
            np.testing.assert_array_equal(fresh, previous)
    result = {}
    for (theme, state), normal, protected in zip(cases, frames[:4], frames[4:], strict=True):
        for frame in (normal, protected):
            CHART["CHART"]["check_backdrop"](frame, state == "shift")
        ratios = np.stack([SWEEP["ratios"](frame) for frame in (normal, protected)])
        assert ratios[1].min() >= 4.5
        assert (ratios[1, :, 0] > ratios[1, :, 1]).all()
        ref, test = [BAR["transition"](CHART["scan"](im)) for im in (native[theme][state], normal)]
        ref_width, test_width = (curve[:, 2] - curve[:, 0] for curve in (ref, test))
        result[theme, state, scale] = dict(
            ink=ratios, width=abs(ref_width - test_width), midpoint=abs(test[:, 1] - ref[:, 1]),
            left=abs(test[:, 0] - ref[:, 0]), right=abs(test[:, 2] - ref[:, 2]),
            face=abs(CHART["faces"](normal) - CHART["faces"](native[theme][state])).mean((1, 2)))
    return result


def photos(folder, name, report, row, locations):
    """Use the same code hashes as the stripe trial, with real 15 and 13 px labels."""
    path = folder / "photos" / name
    if locations:
        INK["pack"](locations / name, path)
    info = load(path / "capture.json")
    assert info["package"] == report["version"] and info["browser"] == row["browser"]
    run, = info["runs"]
    assert run["adapter"] == row["gpu"] and run["renderer"] == row["device"]
    for key in ("name", "shader", "planner", "finish"):
        assert info["trial"][key] == row[key]
    assert info["trial"]["photos"] == {
        stem: digest((ROOT / "reference/groups" / f"{stem}.png").read_bytes())
        for stem in ("coffee", "brick", "rocket", "chelsea")}
    score, movement = INK["grade"](path, apple=True, factorial=True)
    assert sum(x["labels"] for x in score.values()) == 1280
    assert len(movement) == 10
    failures = [[scene, weight] for scene, values in movement.items()
                for weight, delta in zip(P["WEIGHTS"], values, strict=True) if not delta]
    if name == "base":
        assert not failures, "The shipping control must respond on every live scene"
    return dict(contrast=score, ranges=movement, unresponsive=failures)


def compare(values):
    """Compute each change at both settings. Negative deltas mean smaller error."""
    base, sampling, finish, deep = (np.asarray(values[k]) for k in NAMES)
    assert base.ndim == 2 and base.shape[1] == 5
    assert all(row.shape == base.shape and np.isfinite(row).all() for row in values.values())
    means = {k: round(float(v.mean()), 6) for k, v in values.items()}
    effect = {
        "samplingAtBaseFinish": sampling - base,
        "samplingAtDeepFinish": deep - finish,
        "finishAtBaseSampling": finish - base,
        "finishAtDeepSampling": deep - sampling,
        "interaction": deep - sampling - finish + base,
    }
    changes = {}
    for k in NAMES[1:]:
        diff = (values[k] - base).round(8)
        changes[k] = dict(closer=int((diff < 0).sum()), tied=int((diff == 0).sum()),
                          worse=int((diff > 0).sum()), worstDelta=round(float(diff.max()), 6),
                          worseByThickness=(diff > 0).sum(0).tolist())
    return dict(samples=base.size, means=means, relativeToBase=changes,
                effects={k: round(float(v.mean()), 6) for k, v in effect.items()})


def evaluate(traces):
    names = ("rgb", "excursion", "step")
    rows = {"all": [], "dark": [], "light": [], "heldOutDark": []}
    worst = {}
    for theme, width in CASES:
        native = P["sheet"](P["HERE"] / f"{theme}-forward-{width}.png", None, 2, 2 * width + 1)
        reference = P["samples"](native, 2, width)
        for scale in SCALES:
            group = {k: P["errors"](traces[k, scale][theme, width], reference) for k in NAMES}
            rows["all"].append(group)
            rows[theme].append(group)
            if theme == "dark" and width in HELD_OUT:
                rows["heldOutDark"].append(group)
            for key in names:
                increases = group["sampling"][key] - group["base"][key]
                phase, i = map(int, np.unravel_index(increases.argmax(), increases.shape))
                if key not in worst or worst[key]["delta"] < increases[phase, i]:
                    worst[key] = dict(theme=theme, widthPt=width, scale=scale, phasePt=phase,
                                      thickness=P["WEIGHTS"][i], delta=float(increases[phase, i]))
    past = load(P["HERE"] / "results.json")["totals"]
    totals = {}
    for group, collection in rows.items():
        totals[group] = {}
        for key in names:
            values = {k: np.concatenate([row[k][key] for row in collection]) for k in NAMES}
            assert P["summary"](values["base"], values["deep"]) == past[group][key]
            totals[group][key] = compare(values)
    return dict(groups=totals, largestSamplingDeltas=worst)


def verify(folder, source=None):
    raw = source / "raw" if source else None
    if raw:
        folder.mkdir(parents=True)
        save(folder / "capture.json", load(raw / "capture.json"))
    report = load(folder / "capture.json")
    runs = design(report)
    native = CHART["references"]()
    traces, charts, labels, inputs = {}, {}, {}, {}
    for name in NAMES:
        charts[name] = {}
        for scale in SCALES:
            table = sweep(folder, name, scale, raw)
            traces[name, scale] = table
            inputs[f"{name}-{scale}"] = digest(np.concatenate(list(table.values())).astype("<f8").tobytes())
            charts[name].update(static(folder, name, scale, native, raw))
        labels[name] = photos(folder, name, report, runs[name, 2], source / "matched" if source else None)
    fields = {}
    ink = {}
    for key in ("face", "width", "midpoint", "left", "right"):
        fields[key] = compare({k: np.stack([row[key] for row in charts[k].values()]) for k in NAMES})
    for name in NAMES:
        ratios = np.stack([v["ink"] for v in charts[name].values()])
        assert ratios.shape == (8, 2, 5, 2)
        ink[name] = dict(minByRole=ratios.min((0, 2)).round(5).tolist(),
                         belowTarget=(ratios < 4.5).sum((0, 2, 3)).tolist())
    files = sorted(folder.rglob("*.png")) + sorted(folder.rglob("capture.json"))
    inputs["packed"] = digest("".join(digest(f.read_bytes()) for f in files).encode())
    return dict(inputsSHA256=inputs, weights=list(P["WEIGHTS"]), motion=evaluate(traces),
                stationary=fields, chartInk=ink, protectedLabels=labels)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=HERE)
    parser.add_argument("--pack", type=Path, help="Folder containing raw/ charts and matched/ photo trials")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run with assertions enabled.")
    if args.pack and args.folder.exists():
        parser.error("Choose a new --folder for a new capture.")
    result = verify(args.folder, args.pack)
    path = args.folder / "results.json"
    if args.pack:
        save(path, result)
    assert result == load(path), "Captured inputs or measurements changed"
    for group in ("all", "heldOutDark"):
        for metric, row in result["motion"]["groups"][group].items():
            print(group, metric, row["samples"], row["means"])
    for name, row in result["protectedLabels"].items():
        print(name, "unresponsive live regions", row["unresponsive"])


if __name__ == "__main__":
    main()
