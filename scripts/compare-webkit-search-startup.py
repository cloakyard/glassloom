#!/usr/bin/env python3
"""Regrade check-webkit-search --profile-startup against the same uninstrumented Web ZIP.

Only expansion has screenshot rows. Submission is a separate WKWebView navigation
whose route is verified by XCTest. Page marks do not timestamp displayed pixels.
"""
import argparse
import json
from pathlib import Path
import runpy

from PIL import Image, ImageChops, ImageStat

check = runpy.run_path(str(Path(__file__).with_name("check-webkit-search")))
REFERENCE = check["ROOT"] / "evidence/verification/touch-scale"
MODELS = {"iPhone-17": ("phone", 402, 3, 25), "iPad-A16": ("pad", 820, 2, 24)}
VISITS = ("expansion", "submission")


def read(folder, name):
    return json.loads((folder / f"{name}.json").read_bytes())


def samples(folder, report):
    """Read the resting Search button and the field at each editing stage."""
    _, width, scale, _ = MODELS[report["model"]]
    frames = report["frames"]
    crops = {}
    with Image.open(folder / "controls.webp") as sheet:
        if sheet.format != "WEBP" or sheet.size != (width * scale, len(frames) * 96 * scale):
            raise ValueError(f"Wrong control strip dimensions in {folder}")
        for state in ("selected", "editing", "typed", "returned"):
            x, y, w, h = frames[state]["search" if state == "returned" else "field"]
            y -= check["strip_top"](scale == 3, frames[state])
            if not (0 <= y < y + h <= 96 and 0 <= x < x + w <= width):
                raise ValueError(f"{state} target outside the control strip in {folder}")
            y += list(frames).index(state) * 96
            box = tuple(round(v * scale) for v in (x, y, x + w, y + h))
            crops[state] = sheet.crop(box).convert("RGB")
    rest = check["resting_search"](folder, report, from_strip=True)
    if rest != read(folder, "rest"):
        raise ValueError(f"Resting Search pixels disagree with rest.json in {folder}")
    return rest, crops


def verify_early_selection(trace):
    # Only the first visit is guaranteed to request GLSL. A relaunch may
    # reuse the response. Allow one millisecond for page-clock rounding.
    start, end = trace["glsl"]
    if end - start < 2999:
        raise ValueError("The expansion trace does not show the three-second GLSL delay")
    marks = trace["marks"]
    if not start < marks["pointerdown"] <= marks["pointerup"] <= marks["selected"] < end <= marks["live"]:
        raise ValueError("Search must receive the tap and reach selection while the GLSL response is pending")


def timings(folder, frames, *, delayed=False):
    assets = read(folder, "assets")
    responses = assets["responses"]
    if (assets["cache"] != "default" or assets["delayMs"] != 0 or assets["glslDelayMs"] != (3000 if delayed else 0)
            or set(responses) != {"module", "glsl", "shader"}
            or any(v not in ([200], [200, 304], [200, 200]) for v in responses.values())):
        raise ValueError(f"Expected default caching, the requested delays and successful asset requests in {folder}")
    startup = read(folder, "startup")
    if any(startup[key] != frames[key] for key in ("model", "runtime", "package", "sha256", "submitted")):
        raise ValueError(f"Startup and XCTest metadata disagree in {folder}")
    if any(folder.glob("*.trace")) and check["startup_report"](folder, frames) != startup:
        raise ValueError(f"Raw launch traces disagree with startup.json in {folder}")
    results = {}
    for visit in VISITS:
        trace = startup[visit]["trace"]
        intervals = check["startup_metrics"](trace)
        if intervals != startup[visit]["intervals"] or not {"sourceOverlap", "frameCheck"} <= intervals.keys():
            raise ValueError(f"Missing or inconsistent WebGL intervals for {visit} in {folder}")
        marks = trace["marks"]
        results[visit] = dict(interactive=marks["interactive"], live=marks["live"], pointerdown=marks["pointerdown"],
                              selected=marks["selected"], glsl=trace["glsl"], **intervals)
    check["verify_visits"](startup)
    # Profiles from before the screenshot clock was added have no brackets.
    # Recreate the offsets from absolute timestamps, independent of the pixels.
    if "snapshots" in startup:
        windows = startup["snapshots"]
        if not isinstance(windows, dict) or not all(isinstance(w, dict) for w in windows.values()):
            raise ValueError("Missing screenshot timing records")
        bounds = {key: window.get("unixMs") for key, window in windows.items()}
        if check["snapshot_windows"](bounds, frames["frames"], startup) != windows:
            raise ValueError("Inconsistent screenshot offsets from the live mark")
    if delayed:
        verify_early_selection(startup["expansion"]["trace"])
    return results, responses, [startup[name]["trace"]["origin"] for name in VISITS]


def compare(folder, reference=REFERENCE, *, delayed=False):
    frames = read(folder, "frames")
    model = frames["model"]
    device, _, _, count = MODELS[model]
    baseline = reference / ("search-" + device)
    original = read(baseline, "frames")
    # Dict equality alone misses row reordering, which changes the strip coordinates.
    states = ["start", "selected", "editing", "typed"]
    if device == "pad":
        states.append("outside")
    states.append("returned")
    if (frames != original or list(frames["frames"]) != states or list(original["frames"]) != states
            or frames["submitted"] != "Lake Cove" or frames["runtime"] != "27.3"
            or sum(map(len, frames["frames"].values())) != count):
        raise ValueError(f"Different package, runtime, submission or XCTest bounds in {folder}")
    check["compare_native"](frames)
    before, expected = samples(baseline, original)
    after, actual = samples(folder, frames)
    delta = ImageStat.Stat(ImageChops.difference(expected["returned"], actual["returned"])).mean
    if (max(delta) > 1 or before["samples"]["returned"]["fallbackColor"]
            or after["samples"]["returned"]["fallbackColor"]):
        raise ValueError(f"Returned Search differs from the non-fallback reference in {folder}")
    # The insertion caret can blink. Check the typed face separately so a
    # broken field cannot hide behind a correct returned button.
    medians = {state: ImageStat.Stat(actual[state]).median for state in ("selected", "editing", "typed")}
    typed = ImageStat.Stat(expected["typed"]).median
    if max(abs(a - b) for a, b in zip(medians["typed"], typed)) > 2:
        raise ValueError(f"Typed field differs from the reference in {folder}")
    visits, responses, origins = timings(folder, frames, delayed=delayed)
    return dict(model=model, runtime=frames["runtime"], package=frames["package"],
                submitted=frames["submitted"], identicalRectangles=count, fieldMedianRGB=medians,
                expansionRest=dict(unprofiled=before, profiled=after, returnedMeanAbsoluteRGB=delta),
                glslDelayMs=3000 if delayed else 0, responses=responses,
                originUnixMs=origins, pageMsAndCallbackCounts=visits)


def grade(folders, reference=REFERENCE, *, delayed=False):
    results = []
    seen = set()
    for folder in folders:
        result = compare(folder, reference, delayed=delayed)
        for origin in result["originUnixMs"]:
            key = (result["model"], origin)
            if key in seen:
                raise ValueError(f"Reused navigation in {folder}")
            seen.add(key)
        results.append(result)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profiles", type=Path, nargs="+", help="one or more --profile-startup captures")
    parser.add_argument("--delayed", action="store_true",
                        help="check --delay-glsl-ms 3000 and require selection before the GLSL response on expansion")
    parser.add_argument("--reference", type=Path, default=REFERENCE, help="parent of unprofiled search-phone and search-pad")
    parser.add_argument("--require-matched-rest", action="store_true",
                        help="also fail if either expansion starts with a fallback or changes on return")
    args = parser.parse_args()
    reports = grade(args.profiles, args.reference, delayed=args.delayed)
    print(json.dumps(reports, indent=2))
    if args.require_matched_rest and not all(item["expansionRest"][key]["matched"]
                                             for item in reports for key in ("unprofiled", "profiled")):
        raise SystemExit("Resting Search did not match on every sampled expansion")
