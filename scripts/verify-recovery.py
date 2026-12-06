"""Check real backing-surface replacement against moving, same-size control frames."""
import argparse
import json
from pathlib import Path
import re

import numpy as np
from PIL import Image

PHASES = (("initial", 700, 364), ("resized", 804, 404), ("restored", 700, 364))


def frame(directory, name):
    with Image.open(directory / (name + ".png")) as im:
        return np.asarray(im.convert("RGB"), dtype=np.int16)


def linux_events(directory, scale, appearance):
    trace = (directory / "recovery.log").read_text().splitlines()
    assert len(trace) == 12, (directory, trace)
    log = (directory / "window.log").read_text().splitlines()
    active = f"fixture strength=50 active=true scale={scale} bare=false dark={str(appearance == 'dark').lower()}"
    assert [line for line in log if line.startswith("glass-recovery ")] == trace
    current = None
    for line in log:
        if line.startswith("fixture strength="):
            current = line
        if line == "glass-recovery injected Lost":
            assert current == active, (directory, current)
    events = []
    for i, (_, w, h) in enumerate(PHASES):
        for j in (0, 2):
            idx = i * 4 + j
            assert trace[idx] == "glass-recovery injected Lost"
            match = re.fullmatch(rf"glass-recovery replaced {w*scale}x{h*scale} presented=true elapsed_us=(\d+)",
                                 trace[idx+1])
            assert match, trace[idx+1]
            events.append(int(match[1]))
    adapter = next(line.split("=", 1)[1].strip() for line in (directory / "vulkan.txt").read_text().splitlines()
                   if "deviceName" in line)
    return dict(adapter=adapter, draw_call_us=events)


def check(directory, scale, appearance, mac):
    conditions = json.loads((directory / "conditions.json").read_text()) if mac else {}
    info = dict(os=conditions["initial-a.png"]["os"]) if mac else linux_events(directory, scale, appearance)
    rows = []
    for i, (phase, w, h) in enumerate(PHASES):
        shape = ((h + (32 if mac else 0))*scale, w*scale, 3)
        y, x = np.ogrid[:shape[0], :shape[1]]
        dx = (x+.5)/scale - w/2
        dy = (y+.5)/scale - ((h-64)/2 + (32 if mac else 0))
        distance = np.hypot(np.maximum(np.abs(dx)-86, 0), dy) - 38
        face = (distance < -2) & ((np.abs(dx) > 53) | (np.abs(dy) > 12))
        rim = (distance <= 0) & (distance >= -2)
        for j, pos in enumerate("ab"):
            name = f"{phase}-{pos}"
            recovered = f"{phase}-recovered-{pos}"
            control, after = frame(directory, name), frame(directory, recovered)
            assert control.shape == after.shape == shape, (directory, name, control.shape, after.shape)
            other = frame(directory, f"{phase}-{'ba'[j]}")
            movement = float(np.abs(control-other)[face].mean())
            assert movement > 5, (directory, name, "unchanged backdrop", movement)
            diff = np.abs(control-after)
            assert diff.max() == 0, (directory, name, "stale or changed frame", diff.max(), diff.mean())
            if phase == "restored":
                assert np.array_equal(after, frame(directory, "initial-"+pos)), (directory, name, "resize return")
            row = dict(scene=name, changed_pixels=int((diff.max(axis=2)>0).sum()), face_motion=round(movement, 3))
            if mac:
                native = f"{phase}-swiftui-{pos}"
                for key in (name, recovered, native):
                    c = conditions[key+".png"]
                    assert c["appearance"] == ("NSAppearanceNameAqua" if appearance == "light" else "NSAppearanceNameDarkAqua")
                    assert c["applicationActive"] and c["keyWindow"] and c["mainWindow"] and c["scale"] == scale
                    assert not (c["increaseContrast"] or c["reduceTransparency"])
                    assert c["os"] == info["os"]
                    assert c.get("surfaceGeneration", 0) == i*2 + (j+1 if key == recovered else 0)
                c = conditions[recovered+".png"]
                assert (c["drawableWidth"], c["drawableHeight"]) == (w*scale, h*scale)
                assert c["drawableCount"] == (2 if phase == "resized" else 3)
                error = np.abs(after-frame(directory, native))
                row.update(swiftui_face_mae=round(float(error[face].mean()), 3),
                           swiftui_rim_mae=round(float(error[rim].mean()), 3))
            rows.append(row)
    return dict(**info, frames=rows)


def verify(root, linux=None):
    if linux:
        return {f"{backend}-{scale}": check(root/f"{backend}-{scale}", scale, linux, False)
                for backend in ("x11", "wayland") for scale in (1, 2)}
    return {theme: check(root/theme, 2, theme, True) for theme in ("light", "dark")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--linux", choices=["light", "dark"])
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    report = verify(args.directory, args.linux)
    dest = args.directory/"results.json"
    if args.check_recorded:
        assert json.loads(dest.read_text()) == report, dest
    else:
        dest.write_text(json.dumps(report, indent=2)+"\n")
    print(f"Verified {len(report)*6} recovered surfaces with pixel-identical controls in {args.directory}")
