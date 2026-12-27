#!/usr/bin/env python3
"""Inspect original SwiftUI captures with matching Chromium touch outcomes."""
import argparse
import json
import math
from pathlib import Path
import re
import runpy

HERE = Path(__file__).resolve().parent
tracking = runpy.run_path(str(HERE / "review-scroll-tracking.py"))
catalog = tracking["catalog"]
WEB = HERE.parent / "evidence/web/scroll-origins"
HOME = [0, 1, 50]


def binding(label):
    match = re.fullmatch(r"Alerts ([01]), range ([012]), level (50)", label)
    if not match:
        raise ValueError(f"Unknown binding {label}")
    return list(map(int, match.groups()))


def read_run(folder, family, distance=False):
    case = "testScrollDistance" if distance else "testScrollOrigins"
    report = json.loads((folder / "interactions.json").read_text())
    files = json.loads((folder / "screenshots.json").read_text())
    if (not report["device"].startswith(f"com.apple.CoreSimulator.SimDeviceType.{family}-")
            or set(report["plan"]) != {case}):
        raise ValueError(f"Expected a separate {family} {case} run")
    result = {}
    for mode in ("light", "dark"):
        run = report["modes"][mode]
        if run["status"] or not run["matchingConditions"] or run["tests"] != {case: "Passed"}:
            raise ValueError(f"Unverified {mode} in {folder}")
        window = run["conditions"][case]
        platform = "iOS" if family == "iPhone" else "iPadOS"
        if ((window["platform"], window["appearance"], window["page"]) != (platform, mode, "tracking")
                or not window["os"].startswith("Version 27.")):
            raise ValueError(f"Wrong window in {folder}")
        rows = run["tracking"]
        light = result.get("light", {}).get("rows")
        if not catalog["origins_sequence"](rows, light, distance=distance):
            raise ValueError(f"Wrong contact sequence for {mode} in {folder}")
        for row in rows:
            label = f'{row["zone"]} {row["phase"]} {row["holdMs"]} ms'
            if row["attachment"] != label:
                raise ValueError(f"Mislabelled screenshot for {label}")
            # A different release frame can have the correct dimensions
            # and filename. Regrade the actual pixels being embedded.
            row["png"] = tracking["attachment"](
                folder, mode, window, files, f"{case} {label}.png",
                verify=lambda image: catalog["visible_selection"](image, row, window["scale"]))
            for key in ("before", "after", "afterReset"):
                row[key] = binding(row[key])
        result[mode] = dict(window=window, rows=rows)
    return result


def valid_touch(sample):
    return (sample["trusted"] and sample["hit"] and not sample["multi"]
            and sample["scale"] == 1 and not sample["earlyActions"]
            and sample["ended"] in ("pointerup", "pointercancel")
            and math.isfinite(sample["scroll"]) and 0 < sample["endMs"] < math.inf)


def standalone_tap(sample, before, after):
    if before == after:
        return sample is None
    return (sample is not None and valid_touch(sample) and sample["phase"] == "tap"
            and sample["ended"] == "pointerup" and not sample["scroll"]
            and sample["before"] == before and sample["after"] == after)


def same_path(r, s):
    # Switch crossings use each platform's rail width. The Web fixture
    # has a 63 px hit box. Picker and off-end distances use local units.
    start = (r["from"][0] - r["frame"][0]) / r["frame"][2]
    dx, dy = (b - a for a, b in zip(r["from"], r["to"], strict=True))
    if r["control"] == "Toggle" and r["phase"] in ("left", "right", "edge"):
        dx *= 63 / r["frame"][2]
    if not (abs(s["from"] - start) < .001 and math.dist((s["dx"], s["dy"]), (dx, dy)) < .01):
        return False
    if r["phase"] == "tap":
        return "panMs" not in s
    return (r["holdMs"] - 2 <= s["moveMs"] <= s["panMs"] <= s["endMs"]
            and (r["holdMs"] != 80 or s["panMs"] < 150))


def web_run(path, captures):
    report = json.loads(path.read_text())
    samples = report["samples"]
    if (report["input"] != "Chromium Input.dispatchTouchEvent"
            or not re.fullmatch(r"glassloom-[0-9a-f]{16}", report["version"])
            or len(samples) != 16):
        raise ValueError(f"Unknown Web run in {path}")
    for rows in captures:
        if len(rows) != len(samples):
            raise ValueError(f"Missing touch outcomes in {path}")
        for r, s in zip(rows, samples):
            if (any(s[k] != r[k] for k in ("zone", "phase", "holdMs", "before"))
                    or s["name"] != r["control"] or s["hitZone"] != s["zone"]
                    or not valid_touch(s) or not same_path(r, s)
                    or not standalone_tap(s.get("setup"), HOME, s["before"])
                    or not standalone_tap(s.get("reset"), s["after"], HOME)):
                raise ValueError(f'Unmatched Web contact for {r["attachment"]} in {path}')
    return dict(version=report["version"], chromium=report["chromium"], rows=samples)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iPhone", type=Path)
    parser.add_argument("iPad", type=Path)
    parser.add_argument("--distance", type=Path, nargs=2, metavar=("IPHONE", "IPAD"))
    parser.add_argument("--web", type=Path, default=WEB)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    studies = {name: read_run(getattr(args, name), name) for name in ("iPhone", "iPad")}
    if args.distance:
        for family, folder in zip(studies, args.distance):
            for mode, extra in read_run(folder, family, distance=True).items():
                main_run = studies[family][mode]
                if any(main_run["window"][k] != extra["window"][k] for k in (
                        "os", "width", "height", "scale", "reduceMotion", "reduceTransparency", "increaseContrast")):
                    raise ValueError(f"Unmatched {mode} conditions in {folder}")
                main_run["rows"].extend(extra["rows"])
    captures = [m["rows"] for device in studies.values() for m in device.values()]
    runs = {k: web_run(args.web / f"{k}.json", [rows[:16] for rows in captures])
            for k in ("current", "earlier")}
    if args.distance:
        for name, run in runs.items():
            extra = web_run(args.web / f"{name}-distance.json", [rows[16:] for rows in captures])
            if any(extra[k] != run[k] for k in ("version", "chromium")):
                raise ValueError(f"Unmatched {name} Web builds")
            run["rows"].extend(extra["rows"])
    payload = json.dumps(dict(studies=studies, web=runs), separators=(",", ":"), allow_nan=False)
    template = (HERE / "scroll-origins.html").read_text()
    args.output.write_text(template.replace("__DATA__", payload.replace("<", r"\u003c")))


if __name__ == "__main__":
    main()
