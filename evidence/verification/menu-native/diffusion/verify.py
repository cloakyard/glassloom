"""Compare the menu face and four independent inter-row samples over a 7 pt shift."""
import argparse
import hashlib
import json
import lzma
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
TOOLS = runpy.run_path(str(HERE.parents[3] / "scripts/verify-menu-textures.py"))
SCENES = TOOLS["SCENES"]
require, mae = TOOLS["require"], TOOLS["mae"]
RUNS = ("swiftui", "before", "gpui")
SHAPE = (len(RUNS), len(SCENES), 330, 314, 3)

# Four 1 px rows between commands. Leave the original 12 pt face strip
# entirely out of this sample, including on the shifted and return frames.
ROWS = np.array([58, 106, 154, 202])
COLUMNS = np.r_[23:234, 258:291]


def inter_rows(frame):
    return frame[np.ix_(ROWS, COLUMNS)]


def errors(a, b):
    return {**TOOLS["metrics"](a, b, 2), "rows": mae(inter_rows(a), inter_rows(b))}


def capture(folder, theme, candidate):
    images, runs = [], {}
    for name in RUNS:
        path = folder / theme / (candidate if name == "gpui" else name)
        system, panels, host = TOOLS["read"](path, theme, False)
        with Image.open(path / "rest.png") as image:
            profile = hashlib.sha256(image.info["icc_profile"]).hexdigest()
        runs[name] = dict(os=system, profile=profile, host=host)
        images.append([panels[scene] for scene in SCENES])
    return np.asarray(images, dtype=np.uint8), runs


def measure(images, runs):
    require(images.shape == SHAPE and list(runs) == list(RUNS), "unexpected capture layout")
    require(len({(r["os"], r["profile"]) for r in runs.values()}) == 1, "mixed OS or display")
    # Subtract before taking magnitudes. Reversing light and dark responses
    # can leave the same mean amplitude while changing every pixel.
    reference, *others = images.astype(np.int16)
    native_delta = reference[1] - reference[0]
    scores = {}
    for name, frames in zip(RUNS, [reference, *others]):
        host = runs[name]["host"]
        require(set(host) == set(SCENES) and max(host.values()) <= 2, (name, "background"))
        require(np.array_equal(frames[0], frames[-1]), (name, "stale return"))
        for frame in frames[:2]:
            # A glyph in a horizontal gap would introduce vertical edges
            # on the otherwise vertical striped background.
            neighbors = frame[np.ix_(ROWS + 2, COLUMNS)]
            require(np.max(abs(neighbors - inter_rows(frame))) <= 3, (name, "ink in gap"))
        response = errors(frames[1], frames[0])
        require(min(response["face"], response["rows"]) > 0.1, (name, "stationary"))
        scores[name] = dict(
            response=response,
            change_error=errors(frames[1] - frames[0], native_delta),
            scenes={scene: errors(frames[i], reference[i]) for i, scene in enumerate(SCENES[:-1])},
        )
    return scores


def report(scores):
    old, new = scores["before"], scores["gpui"]
    for region in ("face", "rows"):
        change = [round(scores[run]["response"][region], 2) for run in RUNS]
        print(region, "stripe response (SwiftUI, before, after)", change,
              "signed change error", old["change_error"][region], "→", new["change_error"][region])
    for region in old["scenes"]["stripes"]:
        a, b = ([s[region] for s in r["scenes"].values()] for r in (old, new))
        worse = [scene for scene, x, y in zip(SCENES, a, b) if y > x]
        suffix = " worse on " + ", ".join(worse) if worse else ""
        print(f"{region:8} mean error {np.mean(a):6.3f} → {np.mean(b):6.3f}{suffix}")


def check(scores):
    for region in ("rows", "face"):
        changes = [scores[run]["change_error"][region] for run in ("before", "gpui")]
        require(changes[1] < changes[0], (region, "shift mismatch", changes))
        native, old, new = [scores[name]["response"][region] for name in RUNS]
        require(abs(new - native) < abs(old - native), (region, "shift amplitude", old, new))
    panels = [sum(s["panel"] for s in scores[run]["scenes"].values()) for run in ("before", "gpui")]
    require(panels[1] < panels[0], ("panel mismatch", panels))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, help="read texture runs from both appearances")
    parser.add_argument("--candidate", default="gpui", help="candidate directory under each appearance")
    archive = parser.add_mutually_exclusive_group()
    archive.add_argument("--save", action="store_true", help="replace saved evidence after validation")
    archive.add_argument("--check-recorded", action="store_true", help="also match saved RGB digests and scores")
    args = parser.parse_args()
    if (args.save or args.candidate != "gpui") and not args.capture:
        parser.error("--save and --candidate require --capture")
    path = HERE / "results.json"
    compare = not args.capture or args.check_recorded
    saved = json.loads(path.read_text()) if compare else {}
    results, blobs = {}, {}
    for theme in ("light", "dark"):
        print(theme)
        atlas = HERE / f"{theme}.rgb.xz"
        if args.capture:
            images, runs = capture(args.capture, theme, args.candidate)
        else:
            images = np.frombuffer(lzma.decompress(atlas.read_bytes()), np.uint8).reshape(SHAPE)
            runs = saved[theme]["runs"]
        scores = measure(images, runs)
        report(scores)
        results[theme] = dict(runs=runs, scores=scores, rgb=hashlib.sha256(images.tobytes()).hexdigest())
        if args.save:
            blobs[atlas] = images.tobytes()
    for result in results.values():
        check(result["scores"])
    if compare:
        require(results == saved, "changed archive or scores")
    if args.save:
        for atlas, pixels in blobs.items():
            atlas.write_bytes(lzma.compress(pixels))
        path.write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
