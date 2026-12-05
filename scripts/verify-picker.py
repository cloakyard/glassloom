#!/usr/bin/env python3
"""Grade selection, tracking and keyboard focus independently in real picker windows."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

# (committed index, delivered changes). The pointer previews a segment until an inside release.
EXPECTED = {
    "rest": (0, 0), "held": (0, 0), "middle": (0, 0), "far": (0, 0), "reversed": (0, 0),
    "released": (1, 1), "unselected-down": (1, 1), "outside": (1, 1), "cancelled": (1, 1),
    "clicked": (2, 2), "reselected": (2, 2), "focused": (2, 2), "left": (2, 2),
    "space": (1, 3), "right": (1, 3), "past-end": (1, 3), "space-end": (0, 4),
    "accessibility": (1, 5), "disabled": (1, 5), "disabled-input": (1, 5),
    "alternate-rest": (1, 5), "alternate-held": (1, 5), "alternate-released": (2, 6),
}
CENTERS = np.array([127, 180, 233])


def verify_tree(folder, phase, selected):
    tree = json.loads((folder / (phase + "-ax.json")).read_text())
    groups = [row for row in tree if row["role"] == "AXRadioGroup"]
    assert len(groups) == 1 and groups[0]["name"] == "Range", tree
    choices = [row for row in tree if row["parentRole"] == "AXRadioGroup"]
    assert [row["name"] for row in choices] == ["Near", "Mid", "Far"], choices
    for index, choice in enumerate(choices):
        assert choice["role"] == "AXRadioButton" and choice["value"] == int(index == selected), choice
        assert bool(choice["enabled"]) == (phase != "disabled"), choice


FOCUS = {"focused": 2, "left": 1, "space": 1, "right": 2, "past-end": 0, "space-end": 0,
         "accessibility": 1, "disabled": None}


def measure(path, selected):
    with Image.open(path) as image:
        assert image.width == 720 and image.height in (680, 682), path
        frame = np.asarray(image.convert("RGB"), dtype=float)
    if path.stem in FOCUS:
        # Sample 2 pt outside the face. The focus ring moves before the value changes.
        ring = frame[frame.shape[0] // 2 - 28]
        active = np.flatnonzero(np.max(abs(ring[2*CENTERS] - ring[80]), axis=1) > 18).tolist()
        target = FOCUS[path.stem]
        assert active == ([] if target is None else [target]), (path, "keyboard focus", active)
    # 7 pt above center crosses the flat part of the indicator above the glyphs.
    y = frame.shape[0] // 2 - 14
    row = frame[y]
    blue = (row[:, 2] - row[:, 1] > 68) & (row[:, 2] - row[:, 0] > 110)
    # A focus ring around another segment can also have a blue pixel at its edge.
    xs = np.arange(len(row))
    hits = np.flatnonzero(blue & (abs(xs / 2 - CENTERS[selected]) <= 30))
    assert len(hits) and len(hits) >= 96, (path, "missing accent")
    # Take the solid run through the center. Ignore any detached focus-ring pixels.
    runs = np.split(hits, np.flatnonzero(np.diff(hits) != 1) + 1)
    accent = next(run for run in runs if 2 * CENTERS[selected] in run)
    width = len(accent) / 2
    center = (accent[0] + accent[-1] + 1) / 4
    # Text-free interior samples from all three segments also catch incorrect drag previews.
    face = np.array([np.median(frame[y-1:y+3, 2*x-8:2*x+8], axis=(0, 1)) for x in CENTERS])
    return width, center, face


def filmstrip(folder, target):
    phases = [("rest", "Rest"), ("middle", "Drag to Mid"), ("far", "Drag to Far"),
              ("reversed", "Back to Mid"), ("released", "Release")]
    sheet = Image.new("RGB", (970, 152), "#f5f7f4")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=14)
    for i, (phase, title) in enumerate(phases):
        x = 76 + 178*i
        draw.text((x + 5, 8), title, font=font, fill="#172324")
        for j, source in enumerate(("swiftui", "gpui")):
            y = 31 + 56*j
            if i == 0:
                draw.text((9, y+13), ["SwiftUI", "GPUI"][j], font=font, fill="#172324")
            with Image.open(folder/source/(phase+".png")) as image:
                tile = image.crop((188, 298, 532, 382)).resize((172, 42), Image.Resampling.LANCZOS)
            sheet.paste(tile, (x,y))
    sheet.save(target)


def verify(root):
    result = {}
    for theme in ("light", "dark"):
        folder = root/theme
        data = {}
        settings = []
        for source in ("swiftui", "gpui"):
            path = folder/source
            record = json.loads((path/"input.json").read_text())
            assert not any(record[k] for k in ("reduceTransparency", "increaseContrast", "reduceMotion"))
            assert record["scale"] == 2
            settings.append((record["scale"], record["os"], record["keyboardNavigation"]))
            observed = {phase: (v["selection"], v["changes"]) for phase,v in record["phases"].items()}
            assert observed == EXPECTED, (source, {k:v for k,v in observed.items() if v != EXPECTED.get(k)})
            for stage, selected in (("rest", 0), ("press-mid", 0), ("disabled", 1)):
                verify_tree(path, stage, selected)
            data[source] = {phase: measure(path/(phase+".png"), selected) for phase,(selected,_) in EXPECTED.items()}
            # The held shade travels independently of the selected blue accent.
            faces = data[source]
            for phase, target in (("middle", 1), ("far", 2), ("reversed", 1)):
                delta = faces[phase][2] - faces["rest"][2]
                assert max(abs(delta[target])) >= 12, (theme, source, phase, delta)
                assert np.max(abs(np.delete(delta, target, axis=0))) <= 2, (theme, source, phase, delta)
        assert settings[0] == settings[1], settings
        phases = {}
        for phase, (selected,changes) in EXPECTED.items():
            sw, sc, sf = data["swiftui"][phase]
            gw, gc, gf = data["gpui"][phase]
            face_error = float(np.max(abs(sf-gf)))
            # At focus phases the blue outline can merge optically with the selected fill.
            assert abs(sw-gw) <= 2 and abs(sc-gc) <= 1.5, (theme,phase,sw,gw,sc,gc)
            assert face_error <= 8, (theme,phase,sf,gf)
            phases[phase] = {"focusRingIndex":FOCUS[phase]} if phase in FOCUS else {}
            phases[phase].update({"selection":selected, "changes":changes, "swiftUIWidthPt":sw,
                "gpuiWidthPt":gw, "centerErrorPt":abs(sc-gc), "maxFaceChannelError":face_error})
        result[theme] = phases
        filmstrip(folder, root/(theme+".png"))
    (root/"results.json").write_text(json.dumps(result, indent=2)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    verify(parser.parse_args().directory)
