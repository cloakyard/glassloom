"""Regrade all 800 phase frames, 32 charts and paired GPU timings."""
import argparse
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
previous = runpy.run_path(str(HERE.with_name("material-stratified") / "verify.py"))
VARIANTS = ("base", "twelve")
HELD_OUT = (6, 9, 15)


def check(results):
    current, candidate = (results[name] for name in VARIANTS)
    for layout in ("normal", "shift"):
        for key, value in candidate[layout].items():
            assert value < current[layout][key], (layout, key)
    assert not candidate["higherErrors"]
    assert min(candidate["minInkRatio"][1]) >= 4.5
    for a, b in zip(candidate["minInkRatio"], current["minInkRatio"], strict=True):
        assert all(x >= y for x, y in zip(a, b, strict=True))
    for scale, original in current["phaseDelta"].items():
        for width, change in original.items():
            # Preserve the four-point regression. A successful replay
            # documents this failed candidate, it does not approve it.
            measured = candidate["phaseDelta"][scale][width]
            if width == "4":
                assert measured > change, (scale, width)
            else:
                assert measured < change, (scale, width)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--folder", type=Path, default=HERE)
    parser.add_argument("--timing", nargs="+", type=Path)
    args = parser.parse_args()
    if args.pack and args.folder.resolve() == HERE:
        parser.error("Choose a separate --folder for new results.")
    results = previous["bounded"]["verify"](
        args.folder, args.pack, variants=VARIANTS, widths=previous["WIDTHS"] + HELD_OUT
    )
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
        check(results)
    timing = args.timing or [args.folder / f"timing-{n}.json" for n in "abc"]
    previous["timings"](timing, metadata, "twelve")
    print("16 ordinary and 16 protected charts, 800 phases across ten widths.")
    if not args.pack:
        print("Candidate remains experimental. Four-point stripes regressed at both scales.")


if __name__ == "__main__":
    main()
