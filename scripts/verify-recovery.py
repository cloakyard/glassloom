"""Check real backing-surface replacement against moving, same-size control frames."""
import argparse
import json
from pathlib import Path
import re

import numpy as np
from PIL import Image

PHASES = (("initial", 700, 364), ("resized", 804, 404), ("restored", 700, 364))
METAL_PHASES = (*PHASES[:2], ("blurred", 804, 404), ("blur-resized", 700, 364),
                ("unblurred", 700, 364), PHASES[-1])


def check_background(c, phase):
    opaque = phase in ("initial", "restored")
    blurred = phase in ("blurred", "blur-resized")
    assert c["windowOpaque"] == c["layerOpaque"] == opaque, (phase, "window or layer opacity", c)
    assert c["effectViews"] == c["activeBackdrops"] == int(blurred), (phase, "AppKit backdrop", c)
    return "opaque" if opaque else "blurred" if blurred else "transparent"


def check_idle(directory, conditions, scale, appearance):
    ranges = {}
    for scene, phase in (("opaque", "initial"), ("transparent", "resized"), ("blurred", "blurred"),
                         ("unblurred", "unblurred"), ("redrawn", "unblurred"), ("restored", "restored")):
        name = f"idle-{scene}.png"
        c = conditions[name]
        assert c["appearance"] == ("NSAppearanceNameAqua" if appearance == "light" else "NSAppearanceNameDarkAqua")
        assert c["applicationActive"] and c["keyWindow"] and c["mainWindow"] and c["scale"] == scale
        assert not (c["increaseContrast"] or c["reduceTransparency"])
        assert c["surfaceGeneration"] == 2 * len(METAL_PHASES)
        assert (c["drawableWidth"], c["drawableHeight"], c["drawableCount"]) == (700*scale, 364*scale, 3)
        background = check_background(c, phase)
        with Image.open(directory / name) as image:
            assert "A" in image.getbands(), (name, "missing alpha")
            pixels = np.asarray(image.convert("RGBA"))
        h, w, _ = pixels.shape
        assert (h, w) == (396*scale, 700*scale), (name, pixels.shape)
        # An empty capture would also give zero alpha in the center.
        stripe = pixels[h//4:3*h//4, 12*scale:28*scale].astype(np.int16)
        assert np.all(stripe[:, :, 3] == 255) and np.all(stripe[:, :, 2] > stripe[:, :, 0] + 64), (name, "stripe")
        center = pixels[h//4:3*h//4, w//4:3*w//4, 3]
        ranges[scene] = [int(center.min()), int(center.max())]
        # The system backdrop can apply its own tint in a window-only capture.
        if background != "blurred":
            expected = 255 if background == "opaque" else 0
            assert ranges[scene] == [expected, expected], (name, "stale clear alpha", ranges[scene])
    return ranges


def frame(directory, name):
    with Image.open(directory / (name + ".png")) as im:
        return np.asarray(im.convert("RGB"), dtype=np.int16)


def trials(rounds):
    # The published 0.2 captures predate the two reconfiguration cases.
    if rounds is None:
        return [("recovered", "Lost")]
    return [(f"{i}-{fault}", fault) for i in range(1, rounds + 1)
            for fault in ("Lost", "Outdated", "Suboptimal")]


def linux_events(directory, scale, appearance, rounds=None):
    trace = (directory / "recovery.log").read_text().splitlines()
    assert len(trace) == 4 * len(PHASES) * len(trials(rounds)), (directory, len(trace))
    log = (directory / "window.log").read_text().splitlines()
    active = f"fixture strength=50 active=true scale={scale} bare=false dark={str(appearance == 'dark').lower()}"
    assert [line for line in log if line.startswith("glass-recovery ")] == trace
    current = None
    for line in log:
        if line.startswith("fixture strength="):
            current = line
        if line.startswith("glass-recovery injected "):
            assert current == active, (directory, current)
    events = []
    lines = iter(trace)
    for _, w, h in PHASES:
        for _, fault in trials(rounds):
            for _ in "ab":
                injected, result = next(lines), next(lines)
                assert injected == f"glass-recovery injected {fault}", (directory, injected, fault)
                size = f"{w*scale}x{h*scale}"
                if fault == "Lost":
                    match = re.fullmatch(rf"glass-recovery replaced {size} presented=true elapsed_us=(\d+)", result)
                    assert match, result
                    events.append(int(match[1]))
                else:
                    assert result == f"glass-recovery reconfigured {size} presented=true", result
    adapter = next(line.split("=", 1)[1].strip() for line in (directory / "vulkan.txt").read_text().splitlines()
                   if "deviceName" in line)
    return dict(adapter=adapter, draw_call_us=events)


def check(directory, scale, appearance, mac, rounds=None, *, legacy_metal=False):
    conditions = json.loads((directory / "conditions.json").read_text()) if mac else {}
    info = dict(os=conditions["initial-a.png"]["os"]) if mac else linux_events(directory, scale, appearance, rounds)
    rows = []
    phases = METAL_PHASES if mac and not legacy_metal else PHASES
    for i, (phase, w, h) in enumerate(phases):
        shape = ((h + (32 if mac else 0))*scale, w*scale, 3)
        y, x = np.ogrid[:shape[0], :shape[1]]
        dx = (x+.5)/scale - w/2
        dy = (y+.5)/scale - ((h-64)/2 + (32 if mac else 0))
        distance = np.hypot(np.maximum(np.abs(dx)-86, 0), dy) - 38
        face = (distance < -2) & ((np.abs(dx) > 53) | (np.abs(dy) > 12))
        rim = (distance <= 0) & (distance >= -2)
        for j, pos in enumerate("ab"):
            name = f"{phase}-{pos}"
            control = frame(directory, name)
            assert control.shape == shape, (directory, name, control.shape)
            other = frame(directory, f"{phase}-{'ba'[j]}")
            movement = float(np.abs(control-other)[face].mean())
            assert movement > 5, (directory, name, "unchanged backdrop", movement)
            if phase == "restored":
                assert np.array_equal(control, frame(directory, "initial-"+pos)), (directory, name, "resize return")
            changed = 0
            for suffix, _ in trials(rounds):
                recovered = f"{phase}-{suffix}-{pos}"
                after = frame(directory, recovered)
                assert after.shape == shape, (directory, recovered, after.shape)
                changed += int(np.count_nonzero(np.any(control != after, axis=2)))
                assert changed == 0, (directory, recovered, "stale or changed frame", changed)
            row = dict(scene=name, changed_pixels=changed, face_motion=round(movement, 3))
            if mac:
                native = f"{phase}-swiftui-{pos}"
                for key in (name, recovered, native):
                    c = conditions[key+".png"]
                    assert c["appearance"] == ("NSAppearanceNameAqua" if appearance == "light" else "NSAppearanceNameDarkAqua")
                    assert c["applicationActive"] and c["keyWindow"] and c["mainWindow"] and c["scale"] == scale
                    assert not (c["increaseContrast"] or c["reduceTransparency"])
                    assert c["os"] == info["os"]
                    assert c.get("surfaceGeneration", 0) == i*2 + (j+1 if key == recovered else 0)
                    if not legacy_metal:
                        row["background"] = check_background(c, phase)
                    if not legacy_metal or key == recovered:
                        assert (c["drawableWidth"], c["drawableHeight"]) == (w*scale, h*scale)
                        assert c["drawableCount"] == (2 if phase in ("resized", "blurred") else 3)
                error = np.abs(after-frame(directory, native))
                row.update(swiftui_face_mae=round(float(error[face].mean()), 3),
                           swiftui_rim_mae=round(float(error[rim].mean()), 3))
            rows.append(row)
    if mac and not legacy_metal:
        info["idle_alpha"] = check_idle(directory, conditions, scale, appearance)
    if rounds is not None:
        info.update(rounds=rounds, matched_frames=len(rows) * len(trials(rounds)))
    return dict(**info, frames=rows)


def verify(root, linux=None, rounds=None, *, legacy_metal=False):
    if linux:
        return {f"{backend}-{scale}": check(root/f"{backend}-{scale}", scale, linux, False, rounds)
                for backend in ("x11", "wayland") for scale in (1, 2)}
    return {theme: check(root/theme, 2, theme, True, legacy_metal=legacy_metal) for theme in ("light", "dark")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--linux", choices=["light", "dark"])
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--rounds", type=int, help="Linux passes through Lost, Outdated and Suboptimal")
    args = parser.parse_args()
    dest = args.directory/"results.json"
    previous = json.loads(dest.read_text()) if args.check_recorded else None
    rounds = args.rounds
    if args.linux and rounds is None:
        rounds = previous["x11-1"].get("rounds") if args.check_recorded else 1
    if rounds is not None and (not args.linux or rounds < 1):
        parser.error("--rounds requires Linux and a positive count")
    # Only the previous three-phase archive may omit window and effect metadata.
    legacy_metal = not args.linux and args.check_recorded and len(previous["light"]["frames"]) == 6
    report = verify(args.directory, args.linux, rounds, legacy_metal=legacy_metal)
    if args.check_recorded:
        assert previous == report, dest
    else:
        dest.write_text(json.dumps(report, indent=2)+"\n")
    matched = sum(len(item["frames"]) for item in report.values()) * len(trials(rounds))
    print(f"Verified {matched} recovered surfaces with pixel-identical controls in {args.directory}")
