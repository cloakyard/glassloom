"""Measure contrast under both halves of one label, independent of GPU sampling."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1] / "evidence/verification/luminance-split"
FIELDS = [["black"], ["white"], *[[color, dx] for color in ("black", "white") for dx in (-8, 0, 8)]]
MATERIALS = ("Clear", "Regular", "Frosted")


def pixels(folder, stem, name):
    with Image.open(folder / f"{stem}-{name}.png") as image:
        assert image.size == (1152, 1280)
        return np.asarray(image.convert("RGB"))


def brightness(pixels):
    rgb = pixels / 255
    linear = np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)
    return linear @ [.2126, .7152, .0722]


def contrast(ink, under, choice):
    byte = {"rgb(0, 0, 0)": 0, "rgb(255, 255, 255)": 255}[choice["ink"]]
    assert np.all(ink == byte), choice
    if choice["backing"]:
        assert choice["backing"] == ("light" if not byte else "dark")
        assert np.all(under == 255-byte)
    x, y = brightness(ink), brightness(under)
    return (np.maximum(x, y) + .05) / (np.minimum(x, y) + .05)


def inspect(folder, run):
    stem = run["stem"]
    assert run["face"]["reads"] == 0 and run["combined"]["reads"] == 1
    # Only fully covered pixels in both text polarities count. Discard
    # antialiasing, shadows and every part of the label outside the ink.
    mask = (pixels(folder, stem, "mask") == 255).all(axis=2)
    mask &= (pixels(folder, stem, "reverse") == 0).all(axis=2)
    body, bare, combined, backing = [pixels(folder, stem, name) for name in ("body", "bare", "combined", "backing")]
    for i, a, b in zip(range(len(FIELDS)*3), run["face"]["labels"], run["combined"]["labels"], strict=True):
        row, col = divmod(i, 3)
        assert a["bounds"] == b["bounds"] and a["tone"] == b["tone"] and a["backing"] is None
        assert a["tone"] == ("dark" if row == 0 else "light")
        x, y, w, h = a["bounds"]
        assert abs(x+w/2-(col*192+96)) < 1 and abs(y+h/2-(row*80+40)) < 1
        core = mask[row*160:(row+1)*160, col*384:(col+1)*384]
        ys, xs = np.where(core)
        assert len(xs) >= 500
        if row >= 2:
            boundary = (96 + FIELDS[row][1]) * 2
            assert (xs < boundary).sum() > 100 and (xs >= boundary).sum() > 100
        places = (ys+row*160, xs+col*384)
        inherited = contrast(body[places], bare[places], a)
        explicit = contrast(combined[places], backing[places], b)
        assert explicit.min() >= 4.5, (stem, i, explicit.min())
        if row < 2:
            assert inherited.min() >= 4.5 and not b["backing"]
        if b["backing"] is None:
            assert np.array_equal(bare[places], backing[places])
        # A label-local treatment must not replace the whole glass surface.
        region = np.s_[row*160:(row+1)*160, col*384:(col+1)*384]
        assert np.array_equal(bare[region][:, :96], backing[region][:, :96])
        assert np.array_equal(bare[region][:, -96:], backing[region][:, -96:])
        yield dict(material=MATERIALS[col], field=FIELDS[row], core=len(xs), backed=b["backing"] is not None,
                   body_min=round(float(inherited.min()), 4), body_below=int((inherited < 4.5).sum()),
                   combined_min=round(float(explicit.min()), 4))


def summarize(rows):
    return dict(labels=len(rows), core_pixels=sum(r["core"] for r in rows), backed=sum(r["backed"] for r in rows),
                body_labels_below=sum(bool(r["body_below"]) for r in rows),
                body_pixels_below=sum(r["body_below"] for r in rows), body_min=min(r["body_min"] for r in rows),
                combined_min=min(r["combined_min"] for r in rows))


def verify(folder):
    report = json.loads((folder / "capture.json").read_text())
    assert report["fields"] == FIELDS
    assert [r["stem"] for r in report["runs"]] == ["webgpu-light", "webgpu-dark", "webgl2-light", "webgl2-dark"]
    rows = [item for run in report["runs"] for item in inspect(folder, run)]
    return dict(controls=summarize([r for r in rows if len(r["field"]) == 1]),
                split={m: summarize([r for r in rows if r["material"] == m and len(r["field"]) == 2])
                       for m in MATERIALS})


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=ROOT)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    result = verify(args.folder)
    path = args.folder / "results.json"
    if args.check_recorded:
        assert result == json.loads(path.read_text())
    else:
        path.write_text(json.dumps(result, indent=2)+"\n")
    print(result)
