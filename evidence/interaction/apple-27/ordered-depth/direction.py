"""Separate thumb lead from lag in the same samples used for the travel score."""
import json
from pathlib import Path
import runpy
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / "scripts"))
tracking = runpy.run_path(str(HERE.parents[3] / "scripts/verify-slider-tracking.py"))


def compare(arm, modes):
    report = json.loads((HERE / arm / "results.json").read_text())
    errors = {mode: [] for mode in modes}
    for order in ("first", "reverse"):
        for theme in ("light", "dark"):
            folder = HERE / arm / order / theme
            rows = report["runs"][f"{order}-{theme}"]
            native = tracking["Recording"](folder / "swiftui", theme, compact=True)
            for mode in modes:
                glass = tracking["Recording"](folder / mode, theme, compact=True)
                # A positive difference always means farther along the commanded stroke.
                # Compare at equal fractions of each window's own command interval.
                assert rows[mode]["travel_mae_pt"] == tracking["travel_errors"](native, glass)
                errors[mode].append([
                    np.sign(step) * (glass.sample(leg, True)[:20] - native.sample(leg, True)[:20])
                    for leg, (_, step) in tracking["LEGS"].items()
                ])
    result = {}
    for mode, differences in errors.items():
        windows = np.asarray(differences)
        assert windows.shape == (4, 3, 20)
        result[mode] = {}
        for i, leg in enumerate(tracking["LEGS"]):
            samples = windows[:, i]
            result[mode][leg] = {
                "signed_pt": round(float(samples.mean()), 4),
                "absolute_pt": round(float(np.abs(samples).mean()), 4),
            }
    return result


if __name__ == "__main__":
    direct = ("normal", "double")
    print(json.dumps({
        "slider": compare("slider", direct),
        "automatic": compare("automatic", direct),
        "smooth": compare("smooth", ("normal", "smooth", "smooth-double")),
    }, indent=2))
