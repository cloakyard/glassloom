#!/usr/bin/env python3
"""Embed the paired scroll-tracking screenshots and their XCTest endpoints."""
import argparse
import base64
import json
from pathlib import Path
import runpy

from PIL import Image

HERE = Path(__file__).resolve().parent
catalog = runpy.run_path(str(HERE / "compare-catalog"))
CASE = "testScrollTracking"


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
        size = tuple(round(window[key]*window["scale"]) for key in ("width", "height"))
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
            if files[mode].count(file) != 1:
                raise ValueError(f"Missing or duplicate attachment {file}")
            path = folder / mode / file
            with Image.open(path) as image:
                if image.format != "PNG" or image.size != size:
                    raise ValueError(f"Wrong attachment or scale for {path}")
                image.load()
            images[name] = base64.b64encode(path.read_bytes()).decode("ascii")
        result[mode] = dict(window=window, rows=rows, images=images)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("iPhone", type=Path)
    parser.add_argument("iPad", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    studies = {name: capture(getattr(args, name), name) for name in ("iPhone", "iPad")}
    encoded = json.dumps(studies, separators=(",", ":"), allow_nan=False)
    template = (HERE / "scroll-tracking.html").read_text()
    args.output.write_text(template.replace("__STUDIES__", encoded.replace("<", r"\u003c")))


if __name__ == "__main__":
    main()
