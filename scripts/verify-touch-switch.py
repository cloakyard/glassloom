#!/usr/bin/env python3
"""Check the iOS switch's native white core and lifted rim on the simulator."""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def measure(root, mode, sheet):
    folder = root/mode
    conditions = json.loads((folder/"conditions.json").read_text())
    assert conditions["reduceMotion"] == (mode == "reduced")
    assert not conditions["increaseContrast"] and not conditions["reduceTransparency"]
    scale = conditions["scale"]
    # On iOS and iPadOS 27, Reduce Motion keeps the opaque cap even as
    # the switch moves. Older captures show a transparent lifted lens.
    solid = mode == "reduced" and conditions["os"].removeprefix("Version ").startswith("27.")
    timing = json.loads((folder/"timeline.json").read_text())
    assert scale == timing["scale"] and scale in (2, 3)
    results = {}
    for name, direction in (("switch-on", 1), ("switch-off", -1)):
        times = timing["movieSeconds"][name]
        assert times["down"] < times["frames"]["held"] < times["movementBegan"] < times["up"]
        assert times["frames"]["released"] > times["up"]
        samples = {}
        columns = ("rest", "held", "released")
        phases = ("rest", "held", "mid", "dragged", "released") if solid else columns
        for phase in phases:
            with Image.open(folder/f"{name}-{phase}.png") as im:
                frame = im.convert("RGB")
            w, h = frame.size
            assert (w, h) == (320*scale, 78*scale)
            if name == "switch-on" and phase in columns:
                i = columns.index(phase)
                crop = frame.crop((w//2-50*scale, h//2-27*scale, w//2+50*scale, h//2+27*scale))
                sheet.paste(crop.resize((300,162)), (8+i*308, 70 if mode == "standard" else 277))
            row = np.asarray(frame)[h//2-1:h//2+2].mean(axis=0)
            core = np.flatnonzero(row.min(axis=1) > 230)
            if phase == "held" and not solid:
                assert len(core) == 0
                # Search from the measured resting center to exclude the track boundary.
                x = round(w/2 + samples["rest"]["center_pt"]*scale)
                gradient = np.linalg.norm(np.diff(row, axis=0), axis=1)
                edges = []
                for sign in (-1, 1):
                    a, b = sorted(x + sign*scale*offset for offset in (24, 34))
                    peak = a + int(gradient[a:b].argmax())
                    assert gradient[peak] > 20
                    edges.append(peak+1)
                left, right = edges
                width = (right-left)/scale
                assert 54 <= width <= 62
                samples[phase] = {"rim_span_pt": round(width, 2)}
            else:
                assert 35 <= len(core)/scale <= 39 and np.all(np.diff(core) == 1), (mode, name, phase, len(core)/scale)
                left, right = int(core[0]), int(core[-1])+1
                samples[phase] = {"white_width_pt": round(len(core)/scale, 2)}
            samples[phase]["center_pt"] = round(((left+right)-w)/(2*scale), 2)
        assert direction*(samples["released"]["center_pt"]-samples["rest"]["center_pt"]) > 18
        assert abs(samples["rest"]["center_pt"]-samples["held"]["center_pt"]) < 2
        if solid:
            start, mid, end = (direction*samples[key]["center_pt"] for key in ("held", "mid", "dragged"))
            assert start < mid < end, (name, "Missing switch travel", samples)
            assert abs(samples["dragged"]["center_pt"]-samples["released"]["center_pt"]) < 2, samples
        results[name] = samples
    return results


if __name__ == "__main__":
    root = Path(sys.argv[1])
    sheet = Image.new("RGB", (932, 447), "#faf9f6")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=24)
    for i, name in enumerate(("Off", "Hold", "Release on")):
        draw.text((158+i*308, 17), name, font=font, anchor="mm", fill="#202321")
    for name, y in (("Standard", 52), ("Reduce Motion", 256)):
        draw.text((466, y), name, font=font, anchor="mm", fill="#202321")
    report = {mode: measure(root, mode, sheet) for mode in ("standard", "reduced")}
    (root/"switch.json").write_text(json.dumps(report, indent=2)+"\n")
    sheet.save(root/"switch.png")
    print("SwiftUI touch switch gestures passed", root)
