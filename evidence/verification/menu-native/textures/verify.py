"""Regrade 2× open menu panels, keeping the original texture masks."""
import argparse
import hashlib
import json
import lzma
import runpy
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
TOOLS = runpy.run_path(str(HERE.parents[3] / "scripts/verify-menu-textures.py"))
SCENES = TOOLS["SCENES"]
METRICS = TOOLS["metrics"]
require = TOOLS["require"]
RUNS = ("swiftui", "before", "gpui", "1.25", "1.5", "2.0")
SHAPE = (len(RUNS), len(SCENES), 330, 314, 3)


def capture(root, theme):
    captures, runs = [], {}
    for name in RUNS:
        folder = root / theme / name
        if name not in RUNS[:3]:
            folder = root / name / theme / "gpui"
            profile = (folder.parent / "probe.log").read_text().splitlines()
            require(f"menu.frost.scale={float(name):g}" in profile, (name, "calibration"))
        os, panels, backgrounds = TOOLS["read"](folder, theme, False)
        with Image.open(folder / "rest.png") as image:
            profile = hashlib.sha256(image.info["icc_profile"]).hexdigest()
        runs[name] = dict(os=os, profile=profile, host=backgrounds)
        captures.append([panels[scene] for scene in SCENES])
    return np.asarray(captures, dtype=np.uint8), runs


def check(panels, runs):
    require(panels.shape == SHAPE, panels.shape)
    require(list(runs) == list(RUNS), "missing profile")
    require(len({(r["os"], r["profile"]) for r in runs.values()}) == 1, "different displays")
    scores = {}
    for name, frames in zip(RUNS, panels.astype(np.int16)):
        host = runs[name]["host"]
        require(set(host) == set(SCENES) and max(host.values()) <= 2, (name, host))
        require(np.array_equal(frames[0], frames[-1]), (name, "return"))
        change = METRICS(frames[0], frames[1], 2)["face"]
        require(change > 0.1, (name, "missing stripe response"))
        errors = {scene: METRICS(panels[0, i].astype(np.int16), frames[i], 2)
                  for i, scene in enumerate(SCENES[:-1])}
        scores[name] = dict(stripe_response=change, errors=errors)
        mean = np.mean([values["panel"] for values in errors.values()])
        print(f"{name:8} panel error {mean:6.3f}   stripe response {change:6.3f}")
    for scene in SCENES[:-1]:
        old, new = (scores[n]["errors"][scene] for n in ("before", "gpui"))
        require(new["panel"] < old["panel"], (scene, "panel"))
        require(new["face"] == old["face"], (scene, "changed glass"))
    return scores


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    if args.save and not args.capture:
        parser.error("--save requires --capture")
    path = HERE / "results.json"
    report = {} if args.capture else json.loads(path.read_text())
    for theme in ("light", "dark"):
        print(theme)
        atlas = HERE / f"{theme}.rgb.xz"
        if args.capture:
            panels, runs = capture(args.capture, theme)
        else:
            panels = np.frombuffer(lzma.decompress(atlas.read_bytes()), np.uint8).reshape(SHAPE)
            runs = report[theme]["runs"]
        result = dict(runs=runs, scores=check(panels, runs))
        if args.save:
            atlas.write_bytes(lzma.compress(panels.tobytes()))
            report[theme] = result
        elif not args.capture:
            require(report[theme] == result, (theme, "changed metrics"))
    if args.save:
        path.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
