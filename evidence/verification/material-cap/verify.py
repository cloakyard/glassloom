"""Check bounded sampling and a local center tap against the same inputs and finish."""

import argparse
from pathlib import Path
import runpy

import numpy as np

HERE = Path(__file__).resolve().parent
F = runpy.run_path(str(HERE.with_name("material-factorial") / "verify.py"))
P, INK = F["P"], F["INK"]
load, save, digest = F["load"], F["save"], F["digest"]
CONTROL = ("base", "sampling")
PROBES = ("cap", "center")
NAMES = CONTROL + PROBES


def design(metadata, previous):
    """Tie each texture footprint to the exact shader, planner and finish."""
    runs = {k: v for k, v in F["design"](previous).items() if k[0] in CONTROL}
    for name in PROBES:
        info = metadata[name]
        assert (info["os"], info["build"]) == (previous["os"], previous["build"])
        assert info["version"] == metadata["cap"]["version"]
        for scale, run in zip((2, 1), info["observations"], strict=True):
            assert (run["name"], run["scale"]) == (name, scale)
            runs[name, scale] = run
    sizes = {}
    for scale in (1, 2):
        base = runs["base", scale]
        cap = runs["cap", scale]
        for name in NAMES:
            row = runs[name, scale]
            for key in ("adapter", "gpu", "device", "browser", "finish"):
                assert row[key] == base[key], (name, key)
            for key in ("planner", "shader"):
                assert len(bytes.fromhex(row[key])) == 32 and row[key] == runs[name, 1][key]
        for key in ("bounds", "footprints", "planner"):
            assert cap[key] == runs["center", scale][key], key
        sizes[scale] = {k: [r["width"] * r["height"] for r in runs[k, scale]["footprints"]] for k in NAMES}
        assert len(sizes[scale]["cap"]) == 5
        for i, (old, new) in enumerate(zip(sizes[scale]["sampling"], sizes[scale]["cap"], strict=True)):
            assert (old == new if i < 3 else old > new)
    assert len({runs[k, 1]["shader"] for k in NAMES}) == 4
    assert len({runs[k, 1]["planner"] for k in NAMES}) == 3
    return runs, {str(k): v for k, v in sizes.items()}


def compare(rows):
    values = {k: np.concatenate(v) for k, v in rows.items()}
    output = {}
    for k in NAMES:
        value = values[k]
        assert value.ndim == 2 and value.shape[1] == 5 and np.isfinite(value).all()
        delta = (value - values["base"]).round(8)
        output[k] = dict(mean=round(float(value.mean()), 6), count=value.size,
                         better=int((delta < 0).sum()), worse=int((delta > 0).sum()),
                         worseByThickness=(delta > 0).sum(0).tolist(),
                         worstIncrease=round(max(float(delta.max()), 0.), 6))
    return output


def photos(path, name, package, row, quarter):
    info = load(path / "capture.json")
    run, = info["runs"]
    assert info["package"] == package and info["browser"] == row["browser"]
    assert run["adapter"] == row["gpu"] and run["renderer"] == row["device"]
    for key in ("name", "shader", "planner", "finish"):
        assert info["trial"][key] == row[key]
    assert info["trial"]["photos"] == {
        stem: digest((F["ROOT"] / "reference/groups" / f"{stem}.png").read_bytes())
        for stem in ("astronaut" if quarter else "coffee", "brick", "rocket", "chelsea")}
    score, movement = INK["grade"](path, apple=True, factorial=True, quarter=quarter)
    assert sum(x["labels"] for x in score.values()) == 1280
    assert len(movement) == 10
    failures = [[scene, weight] for scene, values in movement.items()
                for weight, delta in zip(P["WEIGHTS"], values, strict=True) if not delta]
    if name == "base":
        assert not failures
    return dict(contrast=score, peaks=movement, unresponsive=failures)


def verify(folder, source=None):
    if source:
        folder.mkdir(parents=True)
        save(folder / "capture.json", {name: load(source / name / "capture.json") for name in PROBES})
    meta = load(folder / "capture.json")
    previous = load(F["HERE"] / "capture.json")
    runs, sizes = design(meta, previous)
    native = F["CHART"]["references"]()
    labels = {"photos": {}, "quarter": {}}
    charts = {key: {k: [] for k in NAMES} for key in ("face", "width", "midpoint")}
    motion = {key: {k: [] for k in NAMES} for key in ("rgb", "excursion", "step")}
    refs = {(t, w): P["samples"](P["sheet"](P["HERE"] / f"{t}-forward-{w}.png", None, 2, 2*w+1), 2, w)
            for t, w in P["CASES"]}
    for name in NAMES:
        place = folder if name in PROBES else F["HERE"]
        raw = source / name if source and name in PROBES else None
        for scale in (1, 2):
            table = F["sweep"](place, name, scale, raw)
            for key, values in table.items():
                for metric, error in P["errors"](values, refs[key]).items():
                    motion[metric][name].append(error)
            static = F["static"](place, name, scale, native, raw)
            for key in charts:
                charts[key][name].append(np.stack([s[key] for s in static.values()]))
        for series, scores in labels.items():
            legacy = series == "photos" and name in CONTROL
            path = (F["HERE"] if legacy else folder) / series / name
            if source and not legacy:
                INK["pack"](source / series / name, path)
            version = (previous if legacy else meta["cap"])["version"]
            scores[name] = photos(path, name, version, runs[name, 2], series == "quarter")
    files = sorted(folder.rglob("*.png")) + sorted(folder.rglob("capture.json"))
    packed = digest("".join(digest(f.read_bytes()) for f in files).encode())
    return dict(packed=packed, readPixels=sizes, thickness=list(P["WEIGHTS"]),
                stripes={k: compare(v) for k, v in motion.items()},
                stationary={k: compare(v) for k, v in charts.items()}, labels=labels)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--folder", type=Path, default=HERE)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Enable assertions for evidence verification")
    result = verify(args.folder, args.pack)
    if args.pack:
        save(args.folder / "results.json", result)
    assert result == load(args.folder / "results.json")
    for kind in ("stripes", "stationary"):
        for key, scores in result[kind].items():
            print(key, [(k, v["mean"], v["worse"]) for k, v in scores.items()])
    for key, scores in result["labels"].items():
        print(key, {k: v["unresponsive"] for k, v in scores.items()})
