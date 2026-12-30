"""Replay the 16-tap filter, including protected text and two extra stripe widths."""
import argparse
import json
from pathlib import Path
import runpy
from statistics import mean

HERE = Path(__file__).resolve().parent
bounded = runpy.run_path(str(HERE.with_name("material-bounded") / "verify.py"))
VARIANTS = ("base", "stratified", "prefiltered")
WIDTHS = (4, 5, 7, 11, 13, 17)


def compare(results):
    base, wide, filtered = (results[name] for name in VARIANTS)
    for variant in (wide, filtered):
        assert not variant["higherErrors"]
        for layout in ("normal", "shift"):
            for key, value in variant[layout].items():
                assert value < base[layout][key], (key, layout, value)
        assert min(variant["minInkRatio"][1]) >= 4.5
    for role in (0, 1):
        assert wide["minInkRatio"][0][role] < base["minInkRatio"][0][role]
        for state in (0, 1):
            assert filtered["minInkRatio"][state][role] >= base["minInkRatio"][state][role]
    for scale, original in base["phaseDelta"].items():
        assert wide["phaseDelta"][scale]["4"] > original["4"]
        for width, change in original.items():
            assert filtered["phaseDelta"][scale][width] < change, (scale, width)
            if width != "4":
                assert wide["phaseDelta"][scale][width] < change, (scale, width)


def timings(paths, metadata, candidate="prefiltered"):
    profiles = {(r["name"], r["scale"]): r for r in metadata["observations"]}
    times = {(s, n): [] for s in (1, 2) for n in ("base", candidate)}
    for path in paths:
        report = json.loads(path.read_text())
        assert report["version"] == metadata["version"]
        order = [(s, pair, n) for s in (1, 2) for pair in range(8)
                 for n in ((candidate, "base") if pair % 2 else ("base", candidate))]
        for (scale, pair, name), row in zip(order, report["runs"], strict=True):
            assert (row["scale"], row["pair"], row["name"]) == (scale, pair, name)
            profile = profiles[name, scale]
            assert profile["browser"] == report["browser"]
            assert all(profile[k] == row[k] for k in ("device", "shader", "finish"))
            assert len(row["ns"]) == 48 and all(type(ns) is int and ns >= 0 for ns in row["ns"])
            assert sum(row["ns"]) > 0
            times[scale, name].extend(row["ns"])
    for (scale, name), ns in times.items():
        p95 = sorted(ns)[(len(ns)*95+99)//100-1]
        print(f"{scale}x {name} {len(ns)} GPU passes, mean {mean(ns)/1000:.2f} µs, p95 {p95/1000:.2f} µs")
    if paths == [HERE / f"timing-{x}.json" for x in "abc"]:
        assert all(mean(times[s, "prefiltered"]) > mean(times[s, "base"]) for s in (1, 2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--folder", type=Path, default=HERE)
    parser.add_argument("--timing", nargs="+", type=Path)
    args = parser.parse_args()
    if args.pack and args.folder.resolve() == HERE:
        parser.error("Choose a separate --folder for new results.")
    results = bounded["verify"](args.folder, args.pack, variants=VARIANTS, widths=WIDTHS)
    metadata = json.loads((args.folder / "capture.json").read_text())
    finishes = {}
    for row in metadata["observations"]:
        assert finishes.setdefault(row["name"], row["finish"]) == row["finish"]
    assert len(set(finishes.values())) == len(VARIANTS)
    path = args.folder / "results.json"
    if args.pack:
        path.write_text(json.dumps(results, indent=2) + "\n")
    assert results == json.loads(path.read_text())
    if not args.pack:
        compare(results)
    if args.timing:
        timings(args.timing, metadata)
    elif not args.pack and args.folder == HERE:
        timings([HERE / f"timing-{x}.json" for x in "abc"], metadata)
    print("Replayed 24 charts, 24 protected charts and 822 stripe positions at seven widths.")


if __name__ == "__main__":
    main()
