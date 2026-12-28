"""Compare two --stepper outputs captured with the same Linux driver."""
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image


def report(root, group):
    data = json.loads((root / group / "relocation.json").read_text())
    assert f"{data['backend']}-{data['scale']}" == group
    assert data["original"] == [170, 88, 20, 24]
    assert data["relocated"] == [210, 88, 20, 24]
    assert [data[key] for key in ("initial", "pressed", "held", "released", "fresh")] == [12, 14, 14, 14, 12]
    assert data["holdMs"] >= 750
    return data


def image(root, group, phase, scale):
    with Image.open(root / group / (phase + ".png")) as frame:
        assert frame.size == (360 * scale, 200 * scale)
        return np.asarray(frame.convert("RGB"))


before, after = map(Path, sys.argv[1:])
standard = json.loads((before / "results.json").read_text())
assert standard == json.loads((after / "results.json").read_text())
assert set(standard) == {"x11-1", "x11-2", "wayland-1", "wayland-2"}
results = {}
for group, control in standard.items():
    scale = control["scale"]
    run = dict(before=report(before, group), after=report(after, group))
    frames = {}
    for phase in ["rest", "restored", "accessible", "keyboard", "escape", "crossed-early", "crossed-limit"]:
        a, b = (image(root, group, phase, scale) for root in [before, after])
        changed = np.any(a != b, axis=2)
        face = changed[88*scale:112*scale, 170*scale:190*scale]
        frames[phase] = dict(changedFacePixels=int(face.sum()), changedWindowPixels=int(changed.sum()))
    results[group] = dict(control=control, movement=run, frames=frames)
print(json.dumps(results, indent=2))
