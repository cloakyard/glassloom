#!/usr/bin/env python3
"""Measure paired menu captures over identical textures at 2× or on the 1× reduced host."""
import argparse
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
SCENES = ("stripes", "shift", "coffee", "text", "return")
STATES = ("closed", "open", "dismiss")
ORDER = ["rest"] + [f"{state}-{scene}" for scene in SCENES for state in STATES]


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def rgb(path):
    with Image.open(path) as frame:
        return np.array(frame.convert("RGB"), dtype=np.int16)


def mae(a, b):
    return round(float(np.abs(a-b).mean()), 4)


def source(scene, theme, scale):
    name = {"text": f"page-{theme}", "coffee": "coffee"}.get(scene, "stripes")
    frame = rgb(ROOT/f"reference/groups/{name}.png")
    h, w = frame.shape[:2]
    y, x = h//2-180, w//2-240 + 14*(scene == "shift")
    crop = frame[y:y+360, x:x+480]
    # Different downsampling filters at 1× are scored separately from the lens.
    return crop if scale == 2 else crop.reshape(180, 2, 240, 2, 3).mean(axis=(1, 3))


def bare_host(card, profile):
    # Compare the bare host against the sRGB source, without converting
    # the measured glass, the edge pixels or the exact dismissal check.
    if not profile:
        return card
    from PIL import ImageCms
    source_profile = ImageCms.ImageCmsProfile(io.BytesIO(profile))
    color = ImageCms.profileToProfile(Image.fromarray(card.astype(np.uint8)),
                                      source_profile, ImageCms.createProfile("sRGB"))
    return np.asarray(color, dtype=np.int16)


def read(folder, theme, reduced):
    receipt = json.loads((folder/"events.json").read_text())
    scale = 1 if reduced else 2
    for key, expected in dict(sweep="menu-textures", dark=theme == "dark", scale=scale,
                              key=True, keyboardNavigation=not reduced, increaseContrast=False,
                              reduceMotion=reduced, reduceTransparency=reduced).items():
        require(receipt[key] == expected, f"{folder} unexpected {key}")
    require([e["name"] for e in receipt["events"]] == ORDER, f"{folder} event order")
    require({p.stem for p in folder.glob("*.png")} == set(ORDER), f"{folder} frames")
    cards = {}
    profiles = set()
    sizes = set()
    for event in receipt["events"]:
        name = event["name"]
        require(event["actions"] == event["selection"] == 0 and event["focused"] == (not reduced),
                f"{folder}/{name} unexpected interaction")
        with Image.open(folder/f"{name}.png") as image:
            # A 2× GPUI content window can include two bottom scanlines.
            # Preserve the same origin and crop, as in the keyboard replay.
            heights = (340,) if reduced else (680, 682)
            require(image.width == 640*scale and image.height in heights,
                    f"{folder}/{name} dimensions")
            sizes.add(image.size)
            profiles.add(image.info.get("icc_profile"))
            box = (52*scale, 103*scale, 292*scale, 283*scale)
            cards[name] = np.array(image.crop(box).convert("RGB"), dtype=np.int16)
    require(len(sizes) == 1, f"{folder} changed window size")
    require(len(profiles) == 1, f"{folder} changed display profile")
    profile = profiles.pop()
    require(np.ptp(cards["rest"][10*scale:], axis=(0, 1)).max() <= 1, f"{folder} initial host")
    panels, hosts = {}, {}
    for scene in SCENES:
        closed, opened, dismissed = (cards[f"{state}-{scene}"] for state in STATES)
        expected = source(scene, theme, scale)
        error = mae(closed if reduced else bare_host(closed, profile), expected)
        require(error <= (8 if reduced else 2), f"{folder}/{scene} wrong background {error}")
        require(np.array_equal(closed, dismissed), f"{folder}/{scene} stale dismissal")
        region = np.s_[2*scale:167*scale, 41*scale:198*scale]
        require(mae(opened[region], closed[region]) > 10, f"{folder}/{scene} missing panel")
        # The 20 pt blur darkens even the left margin of the crop. Compare
        # the furthest 3 pt per pixel, allowing only a small shadow.
        delta = closed[:, :3*scale] - opened[:, :3*scale]
        require(delta.min() >= -1 and delta.max() <= 2, f"{folder}/{scene} stale host")
        panels[scene] = opened[region]
        hosts[scene] = error
    require(np.array_equal(panels["stripes"], panels["return"]), f"{folder} did not return")
    return receipt["os"], panels, hosts


def metrics(native, actual, scale):
    # The tree uses a fixed 157 × 165 pt root. Keep a clean vertical strip
    # between the commands and chevrons for the material response.
    y, x = (np.indices((165*scale, 157*scale)) + .5)/scale
    depth = 13 - np.hypot(np.maximum(abs(x-78.5)-65.5, 0), np.maximum(abs(y-82.5)-69.5, 0))
    corners = (abs(x-78.5) > 57.5) & (abs(y-82.5) > 61.5)
    masks = dict(panel=depth >= 0, rim=(depth >= 0) & (depth < 2),
                 corners=corners & (depth < 3),
                 face=(x >= 117) & (x < 129) & (y >= 9) & (y < 123))
    return {name: mae(native[area], actual[area]) for name, area in masks.items()}


def compare(root, theme, reduced):
    native, a, hosts_a = read(root/theme/"swiftui", theme, reduced)
    platform, b, hosts_b = read(root/theme/"gpui", theme, reduced)
    require(native == platform, f"{theme} different operating systems")
    if not reduced:
        with Image.open(root/theme/"swiftui/rest.png") as left, Image.open(root/theme/"gpui/rest.png") as right:
            require(left.info.get("icc_profile") == right.info.get("icc_profile"),
                    f"{theme} different display profiles")
    scale = 1 if reduced else 2
    scores = {scene: metrics(a[scene], b[scene], scale) for scene in SCENES[:-1]}
    shifts = {name: metrics(p["stripes"], p["shift"], scale)["face"]
              for name, p in (("swiftui", a), ("gpui", b))}
    if reduced:
        require(max(shifts.values()) <= 1, f"{theme} stripes leaked through solid material")
    else:
        require(min(shifts.values()) > 0.1, f"{theme} stationary glass over moving stripes")
    return dict(os=native, scale=scale, reduced=reduced, host=dict(swiftui=hosts_a, gpui=hosts_b),
                errors=scores, stripe_response=shifts)


def check_default(result):
    # Keep the same two-level face tolerance as the uniform color study.
    # These thresholds apply only to the shipped reduced-transparency profile.
    for theme, row in result.items():
        for scene, errors in row["errors"].items():
            require(errors["face"] <= 2, f"{theme} {scene} material mismatch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--reduced", action="store_true")
    parser.add_argument("--baseline", action="store_true", help="regrade the earlier neutral fallback")
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    if args.baseline and not args.reduced:
        parser.error("--baseline requires --reduced")
    result = {theme: compare(args.root, theme, args.reduced) for theme in ("light", "dark")}
    path = args.root/"results.json"
    if args.check_recorded:
        require(json.loads(path.read_text()) == result, f"{path} changed")
    else:
        path.write_text(json.dumps(result, indent=2)+"\n")
    if args.reduced and not args.baseline and not (args.root/"profile.calibration").exists():
        check_default(result)
    for theme, row in result.items():
        print(theme, "material MAE", {k: v["face"] for k, v in row["errors"].items()},
              "7 pt stripe response", row["stripe_response"])
