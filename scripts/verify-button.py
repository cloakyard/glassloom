#!/usr/bin/env python3
"""Grade the desktop button from the pixels and action receipts of both live applications."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

PHASES = ("rest", "held", "drag-inside", "drag-out", "reentered", "released", "cancelled")
PRESSED = {"held", "drag-inside", "reentered"}


def measurements(path):
    with Image.open(path) as source:
        frame = np.array(source.convert("RGB"), dtype=float)
    # The 8 pt transect misses the label. Exclude the separate keyboard focus ring.
    gradient = np.linalg.norm(np.diff(frame[164], axis=0), axis=1)
    edges = []
    for lo, hi in ((268, 301), (419, 452)):
        i = lo + int(np.argmax(gradient[lo:hi]))
        assert gradient[i] > 5, (path, "missing rim")
        edges.append(i+1)
    # Two 24 x 2 pt patches inside the face above and below the text.
    patches = np.concatenate([frame[y:y+4, 336:384].reshape(-1, 3) for y in (157, 199)])
    return (edges[1]-edges[0])/2, np.median(patches, axis=0)


def check_input(receipt, source, *, reduced=False):
    ax = receipt["accessibility"]
    assert ax["role"] == "AXButton" and ax["name"] == "Soundings" and ax["action"] == "AXPress"
    assert ax["disabledEnabledAttribute"] is False and ax["removed"]
    assert receipt["reduceTransparency"] is reduced
    assert not any(receipt[k] for k in ("increaseContrast", "reduceMotion"))
    assert receipt["scale"] == 2
    counts = receipt["actions"]
    for phase in PHASES[:5]:
        assert counts[phase] == 0, (phase, counts)
    assert counts["released"] == counts["cancelled"] == counts["focused"] == 1
    focused = int(ax["keyboardFocused"])
    assert counts["space-down"] == 1 + focused
    assert counts["space-repeat"] == counts["space-up"] == counts["return"] == 1 + 2*focused
    assert counts["ax-press"] == counts["return"]+1
    assert counts["ax-press"] == counts["disabled"] == counts["disabled-ax"] == counts["disabled-pointer"]
    disabled_actions = counts["disabled-input"] - counts["disabled"]
    # SwiftUI 27.2.1 can deliver one Space when a focused button becomes disabled.
    assert disabled_actions in ((0, 1) if source == "swiftui" and focused else (0,))
    assert counts["alternate-held"] == counts["disabled-input"]
    assert counts["alternate-released"] == counts["removed"] == counts["alternate-held"]+1


def sheet(output, folder):
    phases = [("rest","Rest"),("held","Pressed"),("drag-out","Outside"),("reentered","Back inside"),("released","Released")]
    image = Image.new("RGB", (816, 180), "#f5f7f4")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=14)
    for col, (phase, label) in enumerate(phases):
        draw.text((100+col*144, 7), label, fill="#172324", font=font)
        for row, source in enumerate(("swiftui","gpui")):
            y = 28+row*75
            if col == 0:
                draw.text((8,y+21), {"swiftui":"SwiftUI","gpui":"GPUI"}[source], fill="#172324", font=font)
            with Image.open(folder/source/(phase+".png")) as frame:
                tile = frame.crop((240,126,480,234)).resize((135,61), Image.Resampling.LANCZOS)
            image.paste(tile, (88+col*144,y))
    image.save(output)


def verify(root):
    result = {}
    for theme in ("light", "dark"):
        folder = root/theme
        faces = {}
        actions = {}
        conditions = None
        for source in ("swiftui", "gpui"):
            d = folder/source
            receipt = json.loads((d/"input.json").read_text())
            check_input(receipt, source)
            settings = tuple(receipt[k] for k in ("os", "scale", "keyboardNavigation"))
            if conditions is not None:
                assert settings == conditions, (theme, "mismatched capture conditions")
            conditions = settings
            if receipt["keyboardNavigation"] or source == "gpui":
                assert receipt["accessibility"]["keyboardFocused"], (theme, source, "focus")
            actions[source] = receipt["actions"]
            values = {phase: measurements(d/(phase+".png")) for phase in
                      (*PHASES, "alternate-rest", "alternate-held", "alternate-released")}
            faces[source] = values
            for phase, (width, rgb) in values.items():
                alternate = phase.startswith("alternate")
                baseline_width, baseline = values["alternate-rest" if alternate else "rest"]
                assert abs(width-baseline_width) <= 2, (theme,source,phase,width,baseline_width)
                expected = (20 if theme=="dark" else -20) if phase in PRESSED or phase=="alternate-held" else 0
                assert np.max(abs(rgb-baseline-expected)) <= 2, (theme,source,phase,rgb-baseline)
        errors = {}
        for phase, (width, rgb) in faces["swiftui"].items():
            actual_width, actual_rgb = faces["gpui"][phase]
            errors[phase] = {"widthErrorPt": abs(width-actual_width), "faceMeanChannelError": round(float(abs(rgb-actual_rgb).mean()),2)}
        assert max(e["widthErrorPt"] for e in errors.values()) <= 2, errors
        assert max(e["faceMeanChannelError"] for e in errors.values()) <= 9, errors
        result[theme] = {"source": {s: {p: {"widthPt": w,"medianRGB": c.tolist()} for p,(w,c) in v.items()}
                                      for s,v in faces.items()}, "error": errors, "actions": actions}
        sheet(root/(theme+".png"), folder)
    (root/"results.json").write_text(json.dumps(result, indent=2)+"\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    verify(parser.parse_args().directory)
