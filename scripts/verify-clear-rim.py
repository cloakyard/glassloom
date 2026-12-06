"""Compare two active-window Clear sweeps with matched SwiftUI references."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image
from fixture import center_y, read_rgb

SCENES = {
    "chart": ("glass", "swiftui-clear"),
    "shifted": ("shifted", "swiftui-clear-shifted"),
    **{name: (name+"-gpui-clear", name+"-swiftui-clear")
       for name in ("ramp", "303030", "888888", "e0e0e0", "2b8a85", "steps")},
}
HELD_OUT = {"shifted": 18, "2b8a85": 9, "steps": 10}  # outer two points, RGB MAE / 255
CONTROLS = ["gpui-regular", "gpui-regular-shifted", "steps-gpui-regular", "steps-gpui-frosted",
            *(f"strength-{v:03}" for v in range(50, 101, 5))]


def record(path, mode, before, after):
    conditions = runpy.run_path(str(Path(__file__).with_name("verify-contrast.py")))["conditions"]
    old, new = before/mode, after/mode
    states = [conditions(folder, mode, "standard") for folder in (old, new)]
    assert states[0] == states[1] and states[0][0]["scale"] == 2
    assert not states[0][0]["reduceTransparency"]
    centers = [center_y(read_rgb(folder, "backdrop"), read_rgb(folder, "glass")) for folder in (old, new)]
    assert centers[0] == centers[1] == round(centers[0])
    cy = int(centers[0])
    box = (428, cy-96, 972, cy+96)
    path.mkdir(exist_ok=True, parents=True)

    def crop(directory, filename):
        with Image.open(directory/(filename+".png")) as source:
            assert source.width == 1400 and source.height >= box[3]
            return source.convert("RGB").crop(box)

    def digest(image):
        return hashlib.sha256(image.tobytes()).hexdigest()

    controls = {}
    for name in CONTROLS:
        hashes = [digest(crop(folder, name)) for folder in (old, new)]
        assert hashes[0] == hashes[1], f"unchanged control moved: {mode}/{name}"
        controls[name] = hashes
    for scene, (actual, native) in SCENES.items():
        reference = crop(new, native)
        previous = crop(old, native)
        background = {"chart": "backdrop", "shifted": "backdrop-shifted"}.get(scene, scene+"-backdrop")
        assert digest(crop(old, background)) == digest(crop(new, background)), (mode, background)
        for label, image in (("swiftui", reference), ("previous-swiftui", previous),
                             ("before", crop(old, actual)), ("after", crop(new, actual))):
            image.save(path/f"{scene}-{label}.png")
    info = dict(conditions=states[0][0], frames_per_run=states[0][1], crop=box, controls_sha256=controls)
    (path/"conditions.json").write_text(json.dumps(info, indent=2)+"\n")


def measure(path, mode):
    info = json.loads((path/"conditions.json").read_text())
    state = info["conditions"]
    assert state["gpuiColorScheme"] == mode and state["scale"] == 2
    assert state["applicationActive"] and state["keyWindow"] and state["mainWindow"]
    assert not state["increaseContrast"] and not state["reduceTransparency"]
    assert set(info["controls_sha256"]) == set(CONTROLS)
    assert all(len(a) == 64 and a == b for a, b in info["controls_sha256"].values())
    y, x = np.indices((192, 544)) + .5
    dx, dy = (x-272)/2, (y-96)/2
    distance = np.hypot(np.maximum(abs(dx)-86, 0), dy)-38
    masks = dict(interior=(distance < -2) & ((abs(dx) > 53) | (abs(dy) > 12)),
                 rim=(distance <= 0) & (distance >= -2))
    rows = {}
    for scene in SCENES:
        native = read_rgb(path, scene+"-swiftui")
        assert native.shape == (192, 544, 3)
        prior = read_rgb(path, scene+"-previous-swiftui")
        drift = np.abs(native-prior)
        # The compositor can round edge samples differently on repeated draws.
        assert drift.max() <= 2 and drift.mean() < .001, (mode, scene, "native pair changed")
        row = {"held_out": scene in HELD_OUT, "native_max_delta": int(drift.max()),
               "native_changed_pixels": int(np.count_nonzero(drift.max(axis=2)))}
        for label in ("before", "after"):
            image = read_rgb(path, scene+"-"+label)
            assert image.shape == native.shape
            delta = np.abs(image-(prior if label == "before" else native))
            row[label] = {key: round(float(delta[mask].mean()), 3) for key, mask in masks.items()}
        assert row["after"]["rim"] < row["before"]["rim"], (mode, scene, row)
        if scene in HELD_OUT:
            assert row["after"]["rim"] < HELD_OUT[scene], (mode, scene, row)
            assert row["after"]["interior"] <= row["before"]["interior"], (mode, scene, row)
        rows[scene] = row
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--record", type=Path, nargs=2, metavar=("BEFORE", "AFTER"))
    action.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    results = {}
    for mode in ("light", "dark"):
        if args.record:
            record(args.directory/mode, mode, *args.record)
        results[mode] = measure(args.directory/mode, mode)
        for name, row in results[mode].items():
            print(f'{mode} {name} · Clear rim {row["before"]["rim"]:.2f} → {row["after"]["rim"]:.2f} / 255')
    summary = args.directory/"results.json"
    if args.check_recorded:
        assert results == json.loads(summary.read_text())
    else:
        summary.write_text(json.dumps(results, indent=2)+"\n")
