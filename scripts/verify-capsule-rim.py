"""Compare active Regular capsules with SwiftUI at the same scroll offsets and on three larger backdrops."""
import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image, ImageCms

from fixture import STRENGTHS, center_y, read_rgb, strength_crop, tile_position
from pack_strength import pack_atlas

scripts = Path(__file__).resolve().parent
wheel = runpy.run_path(str(scripts/"verify-wheel-diagonals.py"))
reference = wheel["archive"]/"mac"
scenes = {
    "chart": ("backdrop", "gpui-regular", "swiftui-regular"),
    "shifted": ("backdrop-shifted", "gpui-regular-shifted", "swiftui-regular-shifted"),
    "steps": ("steps-backdrop", "steps-gpui-regular", "steps-swiftui-regular"),
}
controls = ("glass", "shifted", "steps-gpui-clear", "strength-100", "steps-gpui-frosted")


def record_charts(output, before, after):
    conditions = runpy.run_path(str(scripts/"verify-contrast.py"))["conditions"]
    srgb = ImageCms.createProfile("sRGB")
    for theme in ("light", "dark"):
        dest = output/theme
        dest.mkdir(parents=True, exist_ok=True)
        folders = [root/theme for root in (before, after)]
        states = [conditions(folder, theme, "standard") for folder in folders]
        assert states[0] == states[1]
        state, count = states[0]
        assert state["scale"] == 2 and not state["reduceTransparency"]
        centers = [center_y(read_rgb(f, "backdrop"), read_rgb(f, "glass")) for f in folders]
        assert centers[0] == centers[1] == round(centers[0])
        center = int(centers[0])

        def crop(folder, name):
            with Image.open(folder/(name+".png")) as image:
                assert image.width == 1400 and image.height >= center + 96
                image = image.crop((428, center-96, 972, center+96))
                profile = ImageCms.getOpenProfile(BytesIO(image.info["icc_profile"]))
                return np.asarray(ImageCms.profileToProfile(image.convert("RGB"), profile, srgb))

        digests = {}
        for name in controls:
            digests[name] = [hashlib.sha256(crop(f, name).tobytes()).hexdigest() for f in folders]
            assert digests[name][0] == digests[name][1], (theme, name)
        for scene, (bare, glass, native) in scenes.items():
            np.testing.assert_array_equal(crop(folders[0], bare), crop(folders[1], bare))
            rows = [crop(f, name) for f in folders for name in (glass, native)]
            Image.fromarray(np.vstack(rows)).save(dest/(scene+".png"))
        pack_atlas(folders[1], dest)
        box = strength_crop(1400, center)
        tiles = {}
        for value in STRENGTHS:
            with Image.open(folders[1]/f"strength-{value:03d}.png") as image:
                tile = image.convert("RGB").crop(box)
                tiles[str(value)] = hashlib.sha256(tile.tobytes()).hexdigest()
        record = dict(state=state, frames=count, controls=digests, tile_sha256=tiles)
        (dest/"conditions.json").write_text(json.dumps(record, indent=2)+"\n")


def grade_charts(folder, theme):
    info = json.loads((folder/"conditions.json").read_text())
    state = info["state"]
    assert state["scale"] == 2 and state["gpuiColorScheme"] == theme
    assert state["applicationActive"] and state["keyWindow"] and state["mainWindow"]
    assert not state["increaseContrast"] and not state["reduceTransparency"]
    assert set(info["controls"]) == set(controls)
    assert all(len(a) == 64 and a == b for a,b in info["controls"].values())
    with Image.open(folder/"gpui-strength.webp") as atlas:
        assert atlas.size == (7*800, 3*442) and atlas.info["icc_profile"]
        for index, value in enumerate(STRENGTHS):
            x, y = tile_position(index, 800, 442)
            tile = atlas.crop((x, y, x+800, y+442)).convert("RGB")
            assert hashlib.sha256(tile.tobytes()).hexdigest() == info["tile_sha256"][str(value)]
    y, x = (np.indices((192, 544)) + .5) / 2
    dx, dy = x - 136, y - 48
    distance = np.hypot(np.maximum(abs(dx)-86, 0), dy) - 38
    masks = {"rim": (distance <= 0) & (distance >= -2),
             "interior": (distance < -2) & ((abs(dx) > 53) | (abs(dy) > 12))}
    result = {}
    for scene in scenes:
        with Image.open(folder/(scene+".png")) as atlas:
            assert atlas.mode == "RGB" and atlas.size == (544, 4*192)
            old, native_old, new, native_new = np.split(np.asarray(atlas, dtype=np.int16), 4)
        drift = abs(native_new-native_old)
        # Native redraws can move individual edge samples; compare drift on the
        # same area as each reported error while retaining the peak separately.
        repeat = {name: round(float(drift[mask].mean()), 3) for name,mask in masks.items()}
        assert max(repeat.values()) < .15, (theme, scene, repeat)
        row = {label: {mask: round(float(abs(actual-native)[area].mean()), 2) for mask,area in masks.items()}
               for label,actual,native in (("before",old,native_old), ("after",new,native_new))}
        assert row["after"]["rim"] < row["before"]["rim"], (theme, scene, row)
        result[scene] = {**row, "native_repeat": repeat, "native_max_delta": int(drift.max())}
    return result


def nested(root, page, theme):
    old_dir = reference/page/theme/"forward"
    new_dir = root/"mac"/page/theme/"forward"
    read = wheel["study"]["SCROLL"]["read_image"]
    offsets = wheel["study"]["offsets"]
    result = {"metal": {}, "linux": {}, "linux_rest": {}}
    for stage in wheel["STAGES"]:
        filename = stage + ".png"
        original, repeated = [read(d/"swiftui"/filename, 2) for d in (old_dir, new_dir)]
        old, new = [read(d/"gpui"/filename, 2, True) for d in (old_dir, new_dir)]
        expected = offsets(original, 2, page)
        assert all(offsets(im, 2, page) == expected for im in (repeated, old, new)), (page, theme, stage)
        # Compare the measured capsules; exclude window corners and exposed content.
        drift = max(int(np.abs(original[286:366,x:x+224].astype(int) - repeated[286:366,x:x+224]).max())
                    for x in (88, 548))
        repeat = wheel["lens_error"](original, repeated, 2)
        assert max(repeat.values()) < .15, (page, theme, stage, repeat)
        result["metal"][stage] = {"before": wheel["lens_error"](original, old, 2),
                                  "after": wheel["lens_error"](repeated, new, 2),
                                  "native_repeat": repeat, "native_max_delta": drift}
    for backend, stages in (("x11", wheel["NOTCH_STAGES"]), ("wayland", wheel["STAGES"])):
        mac = (root/"mac"/"notches" if backend == "x11" else root/"mac")/page/theme/"forward/swiftui"
        for scale in (1, 2):
            key = f"{backend}-{scale}"
            linux = root/"linux"/page/theme/key
            previous = wheel["archive"]/"linux"/page/theme/key
            native_before = (reference/"notches" if backend == "x11" else reference)/page/theme/"forward/swiftui"
            rest = {}
            for label, source, target in (("before", previous, native_before), ("after", linux, mac)):
                live, native = read(source/"start.png", scale), read(target/"start.png", 2)
                assert offsets(live, scale, page) == offsets(native, 2, page) == [0, 0, 0]
                rest[label] = wheel["lens_error"](native, live, scale)
            result["linux_rest"][key] = rest
            result["linux"][key] = {}
            for stage in stages:
                native = read(mac/(stage+".png"), 2)
                live = read(linux/(stage+".png"), scale)
                assert offsets(live, scale, page) == offsets(native, 2, page), (page, theme, key, stage)
                result["linux"][key][stage] = wheel["lens_error"](native, live, scale)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--record-charts", nargs=2, type=Path, metavar=("BEFORE", "AFTER"))
    action.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    if args.record_charts:
        record_charts(args.root/"charts", *args.record_charts)
    else:
        result = {
            "charts": {t: grade_charts(args.root/"charts"/t, t) for t in ("light", "dark")},
            "nested": {p: {t: nested(args.root, p, t) for t in ("light", "dark")} for p in ("vertical", "horizontal")},
        }
        scores = [row for p in result["nested"].values() for t in p.values() for row in t["metal"].values()]
        for region in ("rim", "interior"):
            assert sum(s["after"][region] for s in scores) < sum(s["before"][region] for s in scores)
        path = args.root/"results.json"
        if args.check_recorded:
            assert result == json.loads(path.read_text()), path
        else:
            path.write_text(json.dumps(result, indent=2)+"\n")
        print("Regular capsule measurements verified:", args.root)
