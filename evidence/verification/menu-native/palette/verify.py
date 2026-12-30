"""Compare the same 2× window regions in three Mac menu color sweeps."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
TONES = "000000 202020 606060 a0a0a0 e0e0e0 ffffff ff0000 00ff00 0000ff 252830 eee7d6 a3617a d59f36 4261c7 388fa3 000000".split()
# Device RGB codes from the SwiftUI host on this display, not sRGB inputs.
DISPLAY = np.array([
    [v] * 3 for v in (0, 32, 96, 160, 224, 255)
] + [
    [234, 51, 35], [117, 251, 76], [0, 0, 245], [38, 40, 47],
    [237, 231, 216], [154, 100, 121], [205, 161, 75], [73, 96, 192],
    [80, 141, 160], [0, 0, 0],
])
CROP = (170, 195, 516, 555)
REGIONS = {
    "panel": (186, 210, 500, 540),
    "caption": (214, 224, 409, 264),
    "disabled": (214, 272, 355, 311),
    "arrow": (424, 320, 478, 360),
    "divider": (270, 470, 372, 472),
    "left rim": (185, 240, 186, 510),
    "right rim": (500, 240, 501, 510),
    "material": (375, 303, 405, 390),
}


def require(ok, *why):
    if not ok:
        raise ValueError(why)


def read_capture(folder):
    events = json.loads((folder / "events.json").read_text())
    crops, samples, profiles = [], [], set()
    for i, tone in enumerate(TONES):
        for state in ("closed", "open"):
            path = folder / f"{state}-{i:02}-{tone}.png"
            with Image.open(path) as image:
                require(image.width == 1280 and image.height in (680, 682), path, image.size)
                profiles.add(hashlib.sha256(image.info["icc_profile"]).hexdigest())
                samples.append(image.getpixel((960, image.height // 2))[:3])
                if state == "open":
                    crops.append(np.asarray(image.crop(CROP).convert("RGB")))
    require(len(profiles) == 1, folder, "display profile changed")
    return np.concatenate(crops), dict(events=events, samples=samples, profile=profiles.pop())


def check_run(theme, name, atlas, receipt):
    log = receipt["events"]
    require(log["scale"] == 2 and log["dark"] == (theme == "dark")
            and log["key"] and log["sweep"] == "menu-tones", name, theme)
    for key in ("increaseContrast", "reduceMotion", "reduceTransparency", "keyboardNavigation"):
        require(log[key] is False, name, key)
    stages = [f"{state}-{i:02}-{tone}" for i, tone in enumerate(TONES)
              for state in ("closed", "open")]
    require([e["name"] for e in log["events"]] == ["rest", *stages, "finish"], name, "sequence")
    for e in log["events"]:
        require(e["actions"] == e["selection"] == 0 and not e["focused"], name, e)
    samples = np.array(receipt["samples"])
    require(samples.shape == (32, 3) and np.max(abs(samples - DISPLAY.repeat(2, axis=0))) <= 1,
            name, "wrong or stale backdrop")
    require(atlas.shape == (360 * len(TONES), 346, 3), name, atlas.shape)
    require(hashlib.sha256(atlas.tobytes()).hexdigest() == receipt["rgb"], name, "changed pixels")
    panels = atlas.reshape(len(TONES), 360, 346, 3).astype(np.int16)
    require(np.array_equal(panels[0], panels[-1]), name, "did not return to black")
    return panels


def compare(theme, panels):
    error = np.abs(np.stack(panels[1:]) - panels[0])
    print(f"{theme:5}  region      mean RGB error before → after   improved / tied / worse")
    for label, (x, y, r, b) in REGIONS.items():
        x0, y0 = CROP[:2]
        scores = error[:, :, y-y0:b-y0, x-x0:r-x0].mean(axis=(2, 3, 4))
        before, after = scores.mean(axis=1)
        delta = scores[1] - scores[0]
        print(f"       {label:10}   {before:7.3f} → {after:7.3f}              "
              f"{sum(delta < 0):2} / {sum(delta == 0):2} / {sum(delta > 0):2}")
        if label == "material":
            require(np.array_equal(panels[1][:, y-y0:b-y0, x-x0:r-x0],
                                   panels[2][:, y-y0:b-y0, x-x0:r-x0]), theme, label)
            continue
        if label in ("panel", "caption", "arrow"):
            require((delta < 0).all(), theme, label, delta)
        # Check grays and primaries separately from the six mixed colors.
        # The return to black is a repeat, not another test color.
        require(delta[:9].mean() < 0 and delta[9:15].mean() < 0, theme, label, delta)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, help="read original runs from native, before and after")
    parser.add_argument("--save", action="store_true", help="replace the archive after a passing capture")
    args = parser.parse_args()
    if args.save and not args.capture:
        parser.error("--save requires --capture")
    path = HERE / "runs.json"
    runs = {} if args.capture else json.loads(path.read_text())
    images = {}
    for theme in ("light", "dark"):
        panels = []
        for name in ("native", "before", "after"):
            key = f"{theme}-{name}"
            if args.capture:
                atlas, receipt = read_capture(args.capture / name / "tones" / theme)
                runs[key] = dict(receipt, rgb=hashlib.sha256(atlas.tobytes()).hexdigest())
            else:
                with Image.open(HERE / f"{key}.png") as image:
                    atlas = np.array(image)
            images[key] = atlas
            panels.append(check_run(theme, name, atlas, runs[key]))
        compare(theme, panels)
    require(len({entry["profile"] for entry in runs.values()}) == 1, "mixed profiles")
    require(len({entry["events"]["os"] for entry in runs.values()}) == 1, "mixed OS builds")
    if args.save:
        for key, atlas in images.items():
            Image.fromarray(atlas).save(HERE / f"{key}.png", optimize=True)
        path.write_text(json.dumps(runs, indent=2) + "\n")


if __name__ == "__main__":
    main()
