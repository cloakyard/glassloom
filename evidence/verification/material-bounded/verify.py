"""Check the 16-tap standard-material experiment and replay its phase sweeps."""

import argparse
import json
from pathlib import Path
import runpy

import numpy as np

HERE = Path(__file__).resolve().parent
split = runpy.run_path(str(HERE.with_name("material-split") / "verify.py"))
probe, study = split["probe"], split["study"]
VARIANTS = ("base", "compact", "balanced", "windowed")
SCALES = (1, 2)
WIDTHS = (4, 5, 11, 13)


def motion(folder, source, name, scale, width):
    """Check the raw upper band, then measure only the five material interiors."""
    stem, group = f"{name}-{scale}-w{width}", Path("hardware") / name
    names = [f"phase{width}-{scale}-{i}" for i in range(2 * width + 1)]
    stripes = []
    x = np.arange(128 * scale) // scale
    for i, frame in enumerate(split["atlas"](folder, source, stem, group, scale, names, True)):
        expected = np.where(((x + i) // width) % 2, 255, 16)
        assert np.all(frame[0, 512 * scale:] == expected[:, None]), (stem, i)
        stripes.append(probe["stripe_pixels"](frame, scale))
    assert np.array_equal(stripes[0], stripes[-1])
    changes = np.abs(np.diff(np.asarray(stripes, dtype=float), axis=0))
    assert changes.max() > 0
    return float(changes.mean())


def verify(folder, source=None, *, variants=VARIANTS, widths=WIDTHS, check_bounds=None):
    if source:
        folder.mkdir(exist_ok=True, parents=True)
        (folder / "capture.json").write_bytes((source / "capture.json").read_bytes())
    runs = json.loads((folder / "capture.json").read_text())["observations"]
    assert len(runs) == len(variants) * len(SCALES)
    assert len({(r["gpu"], r["browser"]) for r in runs}) == 1
    bounds, shaders = {}, {}
    for run in runs:
        assert run["adapter"] == "hardware" and run["device"]["vendor"] == "apple"
        assert run["device"]["isFallbackAdapter"] is False and "ANGLE Metal Renderer: Apple M" in run["gpu"]
        name, scale = run["name"], run["scale"]
        assert name in variants and scale in SCALES
        assert shaders.setdefault(name, run["shader"]) == run["shader"]
        assert (name, scale) not in bounds
        bounds[name, scale] = run["bounds"]
    assert len(set(shaders.values())) == len(variants)
    if check_bounds:
        check_bounds(runs)
    else:
        for scale in SCALES:
            assert all(bounds[name, scale] == bounds["base", scale] for name in variants)

    native = study["references"]()
    before = study["before"](native)
    results = {}
    baseline = None
    for name in variants:
        scores, minimum, motion_by_scale = [], [], {}
        for scale in SCALES:
            charts, ink, delta, failed = split["replay"](folder, source, name, scale, native, before)
            assert not failed
            scores.extend(charts)
            minimum.append(ink)
            phases = {w: motion(folder, source, name, scale, w) for w in widths}
            phases[8] = delta
            motion_by_scale[str(scale)] = {str(w): round(float(phases[w]), 5) for w in sorted(phases)}
        if baseline is None:
            assert name == "base"
            baseline = scores
        result = {}
        for i, layout in enumerate(("normal", "shift")):
            result[layout] = {
                key: round(float(np.mean([row[key] for row in scores[i::2]])), 5)
                for key in probe["METRICS"]
            }
        # Keep per-chart changes visible even when both layout averages improve.
        keys = probe["METRICS"]
        cases = [(theme, state, scale) for scale in SCALES for theme, state in probe["CHARTS"]]
        result["higherErrors"] = {
            f"{theme}-{state}-{scale}": {
                key: round(row[key] - base[key], 3)
                for key in keys if row[key] > base[key]
            }
            for (theme, state, scale), row, base in zip(cases, scores, baseline, strict=True)
            if any(row[key] > base[key] for key in keys)
        }
        result["minInkRatio"] = np.min(minimum, axis=0).round(3).tolist()
        result["phaseDelta"] = motion_by_scale
        results[name] = result
    return results


def check_findings(results):
    base = results["base"]
    for name in VARIANTS[1:]:
        variant = results[name]
        assert variant["minInkRatio"] == base["minInkRatio"]
        for state in ("normal", "shift"):
            for key in probe["METRICS"]:
                assert variant[state][key] <= base[state][key], (name, state, key)
        for scale, motion in variant["phaseDelta"].items():
            original = base["phaseDelta"][scale]
            assert motion["8"] < original["8"]
            if name == "windowed":
                assert all(motion[w] <= original[w] for w in original)
            else:
                assert motion["4"] > original["4"]
    assert results["windowed"]["higherErrors"] == {
        "dark-normal-2": {"stripChromaMAE": 0.01},
        "dark-shift-2": {"stripChromaMAE": 0.01},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path, help="directory of fresh capture files")
    parser.add_argument("--folder", type=Path, default=HERE)
    args = parser.parse_args()
    if args.pack and args.folder.resolve() == HERE:
        parser.error("Pass --folder with a fresh directory to preserve the recorded run")
    results = verify(args.folder, args.pack)
    output = args.folder / "results.json"
    if args.pack:
        output.write_text(json.dumps(results, indent=2) + "\n")
    assert results == json.loads(output.read_text())
    if not args.pack:
        check_findings(results)
    print("Replayed 32 charts, 32 protected charts and 696 stripe positions at five widths.")
