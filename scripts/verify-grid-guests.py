"""Compare the shared desktop study on Windows and Linux with the SwiftUI grid."""
import argparse
import json
import runpy
from pathlib import Path
import numpy as np
from PIL import Image

probe = runpy.run_path(str(Path(__file__).with_name("verify-grid.py")))
ref = probe["REF"]


def poses():
    for theme, tag, source in probe["scenes"]():
        image = np.asarray(Image.open(ref / (source + ".png")).convert("RGB"))
        points = [[*map(float, coord.split()), i] for coord, i in probe["points"](image).items()]
        yield dict(name=f"{theme}-{tag}", points=points), image


def verify(folder):
    if not __debug__:
        raise RuntimeError("Grid checks require Python assertions. Disable -O and PYTHONOPTIMIZE.")
    fields = json.loads((folder / "fields.json").read_text(encoding="utf-8-sig"))
    windows = "dpi" in fields
    if windows:
        assert fields["dpi"] == 96, "Capture at 100% display scale"
    else:
        assert fields["scale"] == 1
    events = (folder / "tiles.log").read_text().splitlines()
    expected = []
    samples = {}
    for i, (row, native) in enumerate(poses()):
        if i:
            expected.append(f"pose {i}")
        expected.extend(f"hit {n}" for _, _, n in row["points"] if n is not None)
        # This scene uses opaque integer-aligned rectangles. Compare only
        # reference pixels where every 2x2 group represents a solid point.
        natural = native[::2, ::2]
        assert np.array_equal(native, natural.repeat(2, axis=0).repeat(2, axis=1))
        with Image.open(folder / f"{i}.png") as frame:
            pixels = np.asarray(frame.convert("RGB"))
        assert pixels.shape == natural.shape
        error = np.abs(pixels.astype("int16") - natural)
        peak = int(error.max())
        assert peak <= 1, (i, row["name"], peak, np.sum(error.max(axis=2) > 1))
        samples[row["name"]] = dict(peak=peak, contacts=len(row["points"]))
    contacts = sum(row["contacts"] for row in samples.values())
    assert len(samples) == 36 and contacts == 360, "Incomplete reference set"
    assert sum(event.startswith("hit ") for event in expected) == 348
    assert events == expected, "Hit order or count disagrees with SwiftUI centers"
    profile = (folder / "fields.log").read_text().splitlines()
    assert profile == ["profile Touch", "profile Desktop"], profile
    native = json.loads((ref / "fields.json").read_text())["states"]
    steps = ("initial", "focus-first", "touch", "type-first", "tab", "desktop", "type-second", "backtab")
    previous = None
    for stage, step, index in zip(fields["states"], steps, [0,1,1,2,3,3,4,5], strict=True):
        assert stage["step"] == step
        if step in {"touch", "desktop"}:
            assert previous == stage["controls"], step
        previous = stage["controls"]
        for field, target in zip(stage["controls"], native[index]["controls"], strict=True):
            assert field["role"] in (("ControlType.Edit",) if windows else ("entry", "text"))
            for attr in ["name", "enabled", "value", "focused"]:
                assert field[attr] == target[attr], (step, attr, field)
            x, y, w, h = target["bounds"]
            inset = 1 if windows else 0
            assert field["bounds"] == [x+inset, y+inset, w-2*inset, h-2*inset], (step, field, target)
    return dict(frames=samples, contacts=contacts,
                editorObservations=2*len(steps), profiles=profile)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group(required=True)
    options.add_argument("--points", type=Path, help="write the shared list of 360 contacts")
    options.add_argument("--captures", type=Path, help="grade a Windows or Linux output directory")
    args = parser.parse_args()
    if args.points:
        args.points.write_text(json.dumps([row for row, _ in poses()]) + "\n")
    else:
        print(json.dumps(verify(args.captures), indent=2))
