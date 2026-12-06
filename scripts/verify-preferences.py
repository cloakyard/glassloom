"""Regrade captured system preference changes without touching desktop settings."""
import argparse
import json
from pathlib import Path

import numpy as np

from fixture import capsule_masks, center_y, read_rgb

TINT = (0, 25, 50, 75, 100)
STRENGTHS = range(0, 101, 5)
PRESETS = (0, 50, 100)
# Active Regular, constrained to start at 50. Keep these in step with regular_strength_for_tint.
CURVES = {"light": [50, 60, 75, 95, 100], "dark": [50, 55, 55, 85, 100]}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check_settings(log):
    initial = log["before"]
    require(initial == log["after"] and 0 <= initial["tint"] <= 1
            and initial["reduce_transparency"] is False and initial["contrast"] == "standard",
            "Desktop settings were not restored")
    for stop, record in zip(TINT, log["samples"], strict=True):
        require(all(abs(record[field] - stop / 100) < .00001 for field in ("target", "before", "after")),
                f"Unconfirmed slider position at {stop}%")


def error(a, b):
    return round(float(np.abs(a - b).mean()), 3)


def grade(root):
    check_settings(json.loads((root / "settings.json").read_text()))
    build = json.loads((root / "grid/light/conditions.json").read_text())["chart-bare-000.png"]["os"]
    results = {"os": build, "tint_percent": TINT, "appearances": {}}
    for theme, curve in CURVES.items():
        grid = root / "grid" / theme
        bare = read_rgb(grid, "chart-bare-000")
        cy = center_y(bare, read_rgb(grid, "chart-gpui-050"))
        _, masks = capsule_masks(bare, cy)
        interior = masks["interior"]
        require(bare.shape[1] == 1400, "Expected a 2x capture")
        report = {"regular_strength_percent": curve}
        results["appearances"][theme] = report

        rims = {}

        def pixels(group, name, reduced=False):
            directory = root / group / theme
            state = json.loads((directory / "conditions.json").read_text())[name + ".png"]
            expected = dict(scale=2, os=build, gpuiColorScheme=theme, applicationActive=True,
                            mainWindow=True, keyWindow=True, increaseContrast=False,
                            appearance="NSAppearanceName" + ("DarkAqua" if theme == "dark" else "Aqua"),
                            reduceTransparency=reduced, reduceMotion=False)
            if "-swiftui-" in name:
                expected.update(swiftuiContrast="standard", swiftuiReduceTransparency=int(reduced))
            for key, value in expected.items():
                require(state.get(key) == value, f"{directory}/{name} unexpected {key}")
            frame = read_rgb(directory, name)
            require(frame.shape == bare.shape, f"{name} mismatched window geometry")
            rims[group, name] = frame[masks["rim"]]
            return frame[interior]

        solid = None
        for scene in ("chart", "steps"):
            reference = pixels("grid", f"{scene}-bare-000")
            for group in [f"tint-{t:03}" for t in TINT] + ["reduced"]:
                background = pixels(group, f"{scene}-bare-000", group == "reduced")
                require(np.array_equal(reference, background), f"{group} changed {scene} backdrop")
            samples = {s: pixels("grid", f"{scene}-gpui-{s:03}") for s in STRENGTHS}
            row = {"native_delta_from_zero": {}, "reduced_error": {}, "reduced_rim_error": {}}
            report[scene] = row
            for preset in PRESETS:
                name = f"{scene}-swiftui-{preset:03}"
                native = [pixels(f"tint-{t:03}", name) for t in TINT]
                delta = [error(n, native[0]) for n in native]
                require(delta[-1] > 10, f"{scene} {name} missing tint response")
                row["native_delta_from_zero"][str(preset)] = delta
                opaque = pixels("reduced", f"{scene}-gpui-{preset:03}", True)
                if solid is None:
                    solid = opaque[0]
                require(np.all(opaque == solid), "Reduced glass leaked backdrop or changed with strength")
                row["reduced_error"][str(preset)] = error(opaque, pixels("reduced", name, True))
                row["reduced_rim_error"][str(preset)] = error(
                    rims["reduced", f"{scene}-gpui-{preset:03}"], rims["reduced", name])
                if preset != 50:
                    continue
                nearest = [min(STRENGTHS, key=lambda s: error(samples[s], n)) for n in native]
                fixed = [error(n, samples[50]) for n in native]
                mapped = [error(n, samples[s]) for n, s in zip(native, curve, strict=True)]
                row["mapped_rim_error"] = [
                    error(rims[f"tint-{t:03}", name], rims["grid", f"{scene}-gpui-{s:03}"])
                    for t, s in zip(TINT, curve, strict=True)]
                require(max(mapped) < 9 and sum(mapped) < sum(fixed) * .5,
                        f"{theme} {scene} Regular mapping regressed")
                row.update(nearest_regular=nearest, fixed_error=fixed, mapped_error=mapped)
            if scene == "steps":
                require(row["reduced_error"]["50"] < 7, "Neutral reduced Regular tone regressed")
        before = pixels("idle", "before")
        reduced = pixels("idle", "reduced", True)
        restored = pixels("idle", "restored")
        require(np.all(reduced == solid) and error(before, reduced) > 30, "No idle transition")
        require(np.array_equal(before, restored) and np.array_equal(
            rims["idle", "before"], rims["idle", "restored"]), "Idle glass did not recover")
        report.update(reduced_rgb=solid.tolist(), idle_change=error(before, reduced),
                      idle_recovery=error(before, restored))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    results = grade(args.directory)
    path = args.directory / "results.json"
    encoded = json.dumps(results, indent=2) + "\n"
    if args.check_recorded:
        require(path.read_text() == encoded, "Recorded preference results differ")
    else:
        path.write_text(encoded)
    for theme, row in results["appearances"].items():
        steps = row["steps"]
        print(f"{theme} · Regular on neutral steps {np.mean(steps['fixed_error']):.2f} → "
              f"{np.mean(steps['mapped_error']):.2f} · reduced RGB {row['reduced_rgb']} · "
              f"idle recovery error {row['idle_recovery']}")
