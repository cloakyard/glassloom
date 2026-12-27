#!/usr/bin/env python3
"""Embed the paired scroll-tracking screenshots and their XCTest endpoints."""
import argparse
import base64
import json
import math
from pathlib import Path
import re
import runpy

from PIL import Image

HERE = Path(__file__).resolve().parent
catalog = runpy.run_path(str(HERE / "compare-catalog"))
CASE = "testScrollTracking"
SWEEP = "testScrollTiming"


def attachment(folder, mode, window, files, name, *, verify=None):
    if files[mode].count(name) != 1:
        raise ValueError(f"Missing or duplicate attachment {name}")
    path = folder / mode / name
    size = tuple(round(window[key]*window["scale"]) for key in ("width", "height"))
    with Image.open(path) as image:
        if image.format != "PNG" or image.size != size:
            raise ValueError(f"Wrong attachment or scale for {path}")
        image.load()
        if verify:
            verify(image)
    return base64.b64encode(path.read_bytes()).decode("ascii")


def capture(folder, family):
    report = json.loads((folder / "interactions.json").read_text())
    files = json.loads((folder / "screenshots.json").read_text())
    if (not report["device"].startswith(f"com.apple.CoreSimulator.SimDeviceType.{family}-")
            or set(report["plan"]) != {CASE}):
        raise ValueError(f"Expected a separate {family} scroll tracking run")
    result = {}
    for mode in ("light", "dark"):
        run = report["modes"][mode]
        if run["status"] or not run["matchingConditions"] or run["tests"] != {CASE: "Passed"}:
            raise ValueError(f"Unverified {mode} run in {folder}")
        window = run["conditions"][CASE]
        os = "iOS" if family == "iPhone" else "iPadOS"
        if ((window["platform"], window["appearance"], window["page"]) != (os, mode, "tracking")
                or not window["os"].startswith("Version 27.")):
            raise ValueError(f"Wrong window in {folder}")
        rows = run["tracking"]
        if not catalog["tracking_sequence"](rows, result.get("light", {}).get("rows")):
            raise ValueError(f"Unmatched gestures in {folder}")
        images = {}
        for row in rows:
            # Each leftward recovery has a binding receipt. Only the last
            # one has a screenshot, when all three values are restored.
            if row["phase"] == "left":
                continue
            suffix = f'up {row["holdMs"]} ms' if row["phase"] == "up" else "changed"
            name = f'{row["control"]} {suffix}'
            row["image"] = name
            images[name] = None
        for name in (*images, "All values restored"):
            file = f"{CASE} {name}.png"
            images[name] = attachment(folder, mode, window, files, file)
        result[mode] = dict(window=window, rows=rows, images=images)
    return result


def add_timing(study, path, family, *, speeds=False, screenshots=False):
    """Pair each timing sweep with the correct native device and window."""
    report = json.loads(path.read_text())
    if (not report["device"].startswith(f"com.apple.CoreSimulator.SimDeviceType.{family}-")
            or set(report["plan"]) != {SWEEP}):
        raise ValueError(f"Expected a separate {family} timing run")
    files = json.loads((path.parent / "screenshots.json").read_text()) if screenshots else None
    light = None
    for mode, frame in study.items():
        run = report["modes"][mode]
        window = run["conditions"][SWEEP]
        if (run["status"] or not run["matchingConditions"] or run["tests"] != {SWEEP: "Passed"}
                or any(window[k] != frame["window"][k] for k in (
                    "platform", "appearance", "os", "width", "height", "scale", "page",
                    "reduceMotion", "reduceTransparency", "increaseContrast"))):
            raise ValueError(f"Unmatched {mode} timing conditions in {path}")
        rows = run["tracking"]
        if not catalog["timing_sequence"](rows, light, speed_mode=mode if speeds else None):
            raise ValueError(f"Unmatched {mode} timing contacts in {path}")
        if screenshots:
            for row in rows:
                label = f'{row["control"]} up {row["holdMs"]} ms'
                if speeds:
                    label += f' at {row["speed"]}'
                key = f"{SWEEP} {label}"
                frame["images"][key] = attachment(path.parent, mode, window, files, key+".png")
                row["image"] = key
        if not speeds:
            light = rows
        timing = frame.setdefault("timing", [])
        timing.extend(rows)
        timing.sort(key=lambda r: (r["holdMs"], r.get("speed", 300)))


def browser_run(path, reference):
    """Match by gesture, never by the resulting displacement or value."""
    report = json.loads(path.read_text())
    if (report["input"] != "Chromium Input.dispatchTouchEvent"
            or not re.fullmatch("glassloom-[a-f0-9]{16}", report["version"])):
        raise ValueError(f"Unknown Web run in {path}")
    rows = [row for row in report["samples"] if row["phase"] in ("up", "right", "left")]
    if ([(r["name"], r["phase"], r["holdMs"]) for r in rows] !=
            [(r["control"], r["phase"], r["holdMs"]) for r in reference]):
        raise ValueError(f"Unmatched Web gestures in {path}")
    for row in rows:
        if (not row["trusted"] or not row["hit"] or row["multi"] or not math.isfinite(row["scroll"])
                or row["ended"] not in ("pointercancel", "pointerup")
                or any(len(row[k]) != 3 or not all(isinstance(v, int) for v in row[k])
                       for k in ("before", "after"))):
            raise ValueError(f"Invalid Web contact in {path}")
    return dict(version=report["version"], chromium=report["chromium"], rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iPhone", type=Path)
    parser.add_argument("iPad", type=Path)
    parser.add_argument("--timing", type=Path, nargs=2, metavar=("IPHONE_JSON", "IPAD_JSON"))
    parser.add_argument("--speed", type=Path, nargs=2, metavar=("IPHONE_JSON", "IPAD_JSON"))
    parser.add_argument("--timing-images", action="store_true",
                        help="embed timing screenshots stored alongside each interactions.json")
    parser.add_argument("--web", type=Path, help="Chromium touch report from test-touch-scroll.mjs")
    parser.add_argument("--previous", type=Path, help="earlier Web report for comparison")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    studies = {name: capture(getattr(args, name), name) for name in ("iPhone", "iPad")}
    if args.timing_images and not args.timing:
        parser.error("--timing-images requires --timing")
    if args.timing:
        for family, path in zip(studies, args.timing):
            add_timing(studies[family], path, family, screenshots=args.timing_images)
    if args.speed:
        if not args.timing:
            parser.error("--speed requires --timing")
        for family, path in zip(studies, args.speed):
            add_timing(studies[family], path, family, speeds=True, screenshots=args.timing_images)
    if args.previous and not args.web:
        parser.error("--previous requires --web")
    web = [browser_run(path, studies["iPhone"]["light"]["rows"])
           for path in (args.web, args.previous) if path]
    template = (HERE / "scroll-tracking.html").read_text()

    def encode(value):
        return json.dumps(value, separators=(",", ":"), allow_nan=False).replace("<", r"\u003c")

    args.output.write_text(template.replace("__STUDIES__", encode(studies)).replace("__WEB__", encode(web)))


if __name__ == "__main__":
    main()
