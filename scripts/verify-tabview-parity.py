#!/usr/bin/env python3
"""Compare tab destination retention and the Mac flat selection in flight."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
NAV = runpy.run_path(str(HERE / "verify-navigation.py"))
ROOT = NAV["REFERENCE"]
PROOF = ROOT.parents[1] / "verification/tabview"
STEPS = ("folders", "reselect", "library", "retained")
TIMES = (20, 100, 200, 350)
THEMES = ("light", "dark")


def retained(path, scale, metal):
    NAV["check_trace"](path)
    def body(step):
        return NAV["read"](path / (step + ".png"), scale, metal)[50 * scale:]
    for a, b in (("favorites", "expanded"), ("expanded", "reselect"),
                 ("reselect", "retained"), ("restore", "library")):
        assert np.array_equal(body(a), body(b)), (path, a, b)


def package(before, after, dest):
    dest.mkdir(parents=True, exist_ok=True)
    for theme in THEMES:
        for source in (before, after):
            pair = NAV["mac"](source, theme)
            assert pair["os"].startswith("Version 27.")
            assert NAV["compare"](pair["swiftui"], pair["gpui"])["matched_events"] == 12
        for key, folder in (("swiftui", after/theme/"swiftui"), ("before", before/theme/"gpui"),
                            ("after", after/theme/"gpui")):
            atlas = Image.new("RGB", (1240*5, 800*4))
            clock = (folder/"samples.txt").read_text().splitlines()
            for i, step in enumerate(STEPS):
                for j, suffix in enumerate([f"-{t}" for t in TIMES]+[""]):
                    a = NAV["read"](folder / (step+suffix+".png"), 2, key != "swiftui")
                    atlas.paste(Image.fromarray(a.astype(np.uint8)), (1240*j, 800*i))
            name = f"{theme}-{key}"
            atlas.save(dest / (name+".webp"), lossless=True)
            (dest / (name+".txt")).write_text("\n".join(clock)+"\n")


def strips(folder, theme, key):
    name = f"{theme}-{key}"
    clock = (folder/(name+".txt")).read_text().splitlines()
    assert len(clock) == len(STEPS)*len(TIMES)
    with Image.open(folder/(name+".webp")) as atlas:
        assert atlas.size == (6200,3200)
        for i, step in enumerate(STEPS):
            def tile(j):
                return np.asarray(atlas.crop((1240*j,800*i,1240*(j+1),800*(i+1))).convert("RGB"), dtype=np.int16)
            end = tile(4)
            NAV["measure"](end, 2, theme, step)
            last = 0
            for j, delay in enumerate(TIMES):
                label, start, stop = clock[4*i+j].split()
                assert label == f"{step}-{delay}" and last <= float(start) < float(stop)
                last = float(stop)
                frame = tile(j)
                # The selection is moving. Content should already show the
                # requested destination, with at most raster rounding changes.
                assert np.abs(frame[100:]-end[100:]).max() <= 2, (name, label)
                yield frame[:48,470:770]


def verify(folder):
    results = {}
    for theme in THEMES:
        retained(ROOT / theme / "gpui", 2, True)
        retained(ROOT / "windows" / theme, 1, False)
        for backend in ("x11", "wayland"):
            for scale in (1, 2):
                retained(ROOT/"linux"/theme/f"{backend}-{scale}", scale, False)
        ref, old, new = (np.stack(list(strips(folder, theme, key))) for key in ("swiftui","before","after"))
        # The toolbar is neutral in both appearances. Exclude the outer edges of the window.
        def chroma(frames):
            return int(np.ptp(frames, axis=-1).max())
        def error(x):
            return round(float(np.abs(x-ref).mean()), 3)
        results[theme] = dict(reference=chroma(ref), before=chroma(old), after=chroma(new),
                              oldMAE=error(old), newMAE=error(new))
        print(theme, results[theme])
        assert chroma(new) < chroma(old) and chroma(new) <= chroma(ref)+5
    return results


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without Python optimization so the comparisons are enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", nargs=2, type=Path, metavar=("BEFORE","AFTER"))
    parser.add_argument("--folder", type=Path, default=PROOF)
    args = parser.parse_args()
    if args.pack:
        package(*args.pack, args.folder)
    result = verify(args.folder)
    report = args.folder/"results.json"
    if args.pack:
        report.write_text(json.dumps(result, indent=2)+"\n")
    else:
        assert result == json.loads(report.read_bytes())
