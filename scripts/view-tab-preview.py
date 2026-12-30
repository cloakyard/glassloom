#!/usr/bin/env python3
"""Verify reduced-motion tab highlights from rendered pixels and build an offline viewer."""
import argparse
import base64
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/interaction/convergence/search-mobile/compact/immediate/previews"
APIS = ("solid", "WebGL 2", "WebGPU")
TABS = ("guide", "route", "saved", "search")
STEPS = {"selected": None, "press": "guide", "drag": "saved", "cancel": None, "mouse": "route", "outside": None}


def require(valid, message):
    if not valid:
        raise ValueError(message)


def load(folder, before, destination=None):
    report = json.loads((folder / "report.json").read_bytes())
    require(re.fullmatch(r"glassloom-[0-9a-f]{16}", report["version"]), "Invalid build")
    runs = report["runs"]
    require([(r["backend"], r["colorScheme"]) for r in runs] ==
            [(backend, theme) for backend in APIS for theme in ("light", "dark")], "Incomplete appearance matrix")
    images = {}
    for row in runs:
        backend, theme = row["backend"], row["colorScheme"]
        require(row["points"] == dict(guide=[304.5, 54], route=[385.5, 54], saved=[466.5, 54]), "Dock moved")
        require(row["states"].keys() == STEPS.keys(), "Missing gesture")
        if backend == "WebGPU":
            require(row["driver"]["isFallbackAdapter"] is False, "Expected hardware WebGPU")
        if backend == "WebGL 2":
            require(row["driver"] and not re.search("swiftshader|llvmpipe", row["driver"], re.I), "Software WebGL")
        for step, target in STEPS.items():
            state = row["states"][step]
            key = f"{backend}/{theme}/{step}"
            expected = "search" if before or target is None else target
            require(state["tab"] == "guide" and state["search"] == "selected" and not state["motion"], key)
            require(state.get("preview") == target and state["opacity"] == int(expected != "search"), key)
            if target:
                require(abs(state["center"] - row["points"][target][0]) < .15, f"Marker offset at {key}")
            require(state["renderer"].startswith("Opaque") if backend == "solid" else state["renderer"] == backend, key)
            if destination:
                filename = backend.replace(" ", "") + f"-{theme}-{step}.png"
                require(state["file"] == filename, key)
                data = (folder / filename).read_bytes()
                state["file"] = sha256(data).hexdigest() + ".png"
                (destination.parent / state["file"]).write_bytes(data)
            else:
                require(re.fullmatch(r"[a-f0-9]{64}\.png", state["file"]), "Unexpected image path")
                data = (folder.parent / state["file"]).read_bytes()
                require(sha256(data).hexdigest() + ".png" == state["file"], "Image digest changed")
            with Image.open(BytesIO(data)) as image:
                require(image.size == (850, 210) and image.format == "PNG", key)
                # This flat sky has uniform fill above all four labels.
                # Read inside the plate, clear of the glyphs, shadows and rim.
                values = [sum(image.getpixel((x, 85))[:3]) for x in (213, 375, 537, 667)]
                if theme == "light":
                    values = [-value for value in values]
                contrast = max(values) - sorted(values)[-2]
                actual = TABS[values.index(max(values))]
                require(actual == expected and contrast >= 30, f"{key} expected {expected}, saw {actual} at {contrast}")
            images[state["file"]] = base64.b64encode(data).decode()
    if destination:
        destination.mkdir()
        (destination / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    return report, images


def build(archive, output):
    old, old_images = load(archive / "before", True)
    new, new_images = load(archive / "after", False)
    require(old["version"] != new["version"] and old["browser"] == new["browser"], "Expected two builds on one browser")
    payload = json.dumps([old, new, {**old_images, **new_images}], separators=(",", ":")).replace("<", "\\u003c")
    logo = base64.b64encode((ROOT / "site/public/brand/apple-touch-icon.png").read_bytes()).decode()
    template = Path(__file__).with_name("tab-preview.html").read_text()
    output.write_text(template.replace("LOGO_DATA", logo).replace("CAPTURE_DATA", payload))
    print("Verified 72 captures across two builds, three renderers, two appearances and six input states")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--archive", type=Path, default=ARCHIVE)
    parser.add_argument("--pack", nargs=2, type=Path, metavar=("BEFORE", "AFTER"))
    args = parser.parse_args()
    if args.pack:
        args.archive.mkdir(parents=True)
        for index, name in enumerate(("before", "after")):
            load(args.pack[index], index == 0, args.archive / name)
    build(args.archive, args.output)
