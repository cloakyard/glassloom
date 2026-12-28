"""Compare one Web pixel to the mean of four SwiftUI pixels in its footprint."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "scripts"))
GRADE = runpy.run_path(str(ROOT / "scripts/verify-gradients.py"))


def captures(folder):
    reports = json.loads((folder / "results.json").read_bytes())["browsers"]
    assert set(reports) == {"chromium", "firefox", "webkit"}
    records = {}
    for browser, tests in reports.items():
        for test in tests["cases"]:
            theme, scale = test["theme"], test["scale"]
            path = folder / browser / f"{theme}-{scale}"
            for state, digest in test["files"].items():
                assert state.isidentifier() or state in ("lens-standard", "lens-shifted")
                assert hashlib.sha256((path / (state + ".png")).read_bytes()).hexdigest() == digest
            assert len(test["files"]) == 9
            records[browser, theme, scale] = path, test["files"]
    assert len(records) == 12
    return records


def measure(native, frames):
    means, peaks, rms = [], [], []
    for state in GRADE["STATES"]:
        source = dict(GRADE["tiles"](native[state]))
        observed = dict(GRADE["tiles"](frames[state]))
        for kind in ("angular", "partial"):
            area = source[kind].reshape(112, 2, 160, 2, 3).mean(axis=(1, 3))
            error = abs(area - observed[kind][::2, ::2])
            means.append(error.mean())
            peaks.append(error.max())
            rms.append(np.sqrt((error**2).mean()))
    return {key: round(float(max(values)), 4)
            for key, values in [("mean", means), ("peak", peaks), ("rms", rms)]}


def compare(before, after, reference):
    original, revised = captures(before), captures(after)
    result = []
    for key in original:
        browser, theme, scale = key
        if scale == 2:
            assert original[key][1] == revised[key][1], (key, "changed 2x capture")
            continue
        assert scale == 1
        native = GRADE["inspect"](reference / theme / "swiftui", 2, theme)
        old, new = (GRADE["inspect"](data[key][0], 1, theme) for data in (original, revised))
        for state in GRADE["STATES"]:
            score = abs(old[state] - new[state])
            tiles = dict(GRADE["tiles"](score))
            for kind in ("angular", "partial"):
                assert tiles[kind].any()
                tiles[kind].fill(0)
            assert not score.any(), (key, state, "changed outside angular tiles")
        first, last = measure(native, old), measure(native, new)
        assert last["rms"] < first["rms"] and last["peak"] < first["peak"]
        result.append(dict(browser=browser, theme=theme, before=first, after=last))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--reference", type=Path, default=GRADE["REFERENCE"])
    args = parser.parse_args()
    print(json.dumps(compare(args.before, args.after, args.reference), indent=2))
