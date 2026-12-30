"""Recheck live Firefox and WebKit transitions against the saved SwiftUI material chart."""
import argparse
import re
import runpy
from pathlib import Path

import numpy as np

chart = runpy.run_path(str(Path(__file__).with_name("verify-material-contrast.py")))
read, save = chart["read"], chart["save"]
DEFAULT = chart["FINISH"] / "live"
STEPS = [
    "light-normal", "light-shift", "light-contrast-shift", "light-contrast",
    "dark-contrast", "dark-contrast-shift", "dark-shift", "dark-normal",
    "light-restored", "dark-restored", "dark-contrast-return", "light-contrast-return", "light-reset",
]
SCHEME, HIGH = "color-scheme: dark", "contrast: more"
EVENTS = [[HIGH, True], [SCHEME, True], [HIGH, False], [SCHEME, False],
          [SCHEME, True], [HIGH, True], [SCHEME, False], [HIGH, False]]


def verify(folder):
    native = chart["references"]()
    baseline = chart["before"](native)
    previous = read(chart["ARCHIVE"] / "results.json")["web"]
    report = {}
    versions = set()
    for engine, backend in [("firefox", "WebGL 2"), ("webkit", "WebGPU")]:
        for scale in (1, 2):
            key = f"{engine}-{scale}"
            src = folder / "web" / key
            host = read(src / "host.json")
            assert (host["browser"], host["backend"], host["scale"]) == (engine, backend, scale)
            assert host["build"] and re.fullmatch(r"glassloom-[a-f0-9]{16}", host["version"])
            assert host["events"] == EVENTS and host["states"] == STEPS
            versions.add(host["version"])
            frames = {"light": {}, "dark": {}}
            rows = read(src / "states.json")
            assert sorted(r["step"] for r in rows) == sorted(STEPS)
            for row in rows:
                theme, state = row["step"].split("-", 1)
                frames[theme][state] = chart["frame"](src, row, scale)
            checks = report[key] = {}
            for theme, states in frames.items():
                for first, again in [("normal", "restored"), ("contrast", "contrast-return")]:
                    assert np.array_equal(states[first], states[again]), (key, theme, again)
                # Reuse the existing face, ink, stripe and width criteria for both arrangements.
                checks[theme] = {"minimumHighContrast": chart["WEB"]["increased"](theme, states)}
                for step in ("normal", "shift"):
                    checks[theme][step] = chart["compare_live"](
                        states[step], native[theme][step], baseline[theme][step])
            assert np.array_equal(frames["light"]["reset"], frames["light"]["normal"]), key
            chart["check_finish"](checks, previous[f"chromium-{backend.lower().replace(' ', '')}-{scale}"])
            print(key, host["build"], backend, len(rows), "states, 5 exact returns")
    assert len(versions) == 1
    reference = {
        theme: {step: {
            "edgeWidthsPt": chart["edge_widths"](chart["scan"](states[step])).round(2).tolist(),
            "barSignal": chart["bar_signal"](states[step]).round(2).tolist(),
        } for step in ("normal", "shift")} for theme, states in native.items()
    }
    return {"version": versions.pop(), "swiftui": reference, "runs": report}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=DEFAULT)
    parser.add_argument("--pack", type=Path, help="Compact a fresh raw capture into a new folder")
    args = parser.parse_args()
    target = args.folder / "results.json"
    if args.pack:
        chart["archive"]("web", args.pack, args.folder)
        save(target, verify(args.folder))
    else:
        assert verify(args.folder) == read(target)
