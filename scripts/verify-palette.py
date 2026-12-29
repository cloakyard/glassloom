#!/usr/bin/env python3
"""Verify anchored placement, color compositing and the interaction sequence from raw captures."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "evidence/interaction/palette"
STEPS = [line.split(":")[0] for line in (ROOT / "ports/palette.steps").read_text().splitlines()]
THEMES = ("light", "dark")
# Content rects measured from the NSView inside the SwiftUI presentation.
REFERENCE = dict(below=(248, 121), moved=(338, 121), above=(248, 203),
                 right=(217, 162), left=(279, 162))
PANELS = dict(REFERENCE, again=REFERENCE["below"], reopened=REFERENCE["below"],
              flip=REFERENCE["above"], corner=(8, 121), ltr=REFERENCE["left"],
              mirrored=REFERENCE["left"])  # Requested right has no space at x=600.
START = [34, 126, 146, 255]
RED = [255, 126, 146, 255]
COLORS = {name: RED for name in ("red", "green", "blue", "opacity", "red-again", "accept",
                                  "saved", "rollback", "cancel-open", "cancel-button")}
COLORS.update(half=RED[:3]+[128], clear=RED[:3]+[0], undo=[0, 126, 146, 255])
COLORS["cancel-edit"] = COLORS["undo"]
EDIT = {"edit", "wrap-back", "wrap", "red", "green", "blue", "opacity", "clear", "half",
        "reopen", "red-again", "saved", "undo", "cancel-open", "cancel-edit", "rgb"}


def read(path):
    return json.loads(path.read_text())


def frame(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"))


def preview(image, scale, step, rgba=None):
    if rgba is None:
        rgba = COLORS.get(step, START)
    pixels = []
    for x, backing in ((310, 255), (450, 0)):
        expected = np.rint((np.array(rgba[:3])*rgba[3] + backing*(255-rgba[3]))/255)
        block = image[round(260*scale):round(280*scale), round((x-15)*scale):round((x+15)*scale)]
        assert np.max(abs(block - expected)) <= 1, (step, backing, block[0, 0], expected)
        # An individual dithered corner can be one code value darker.
        pixels.append(np.median(block, axis=(0, 1)).round().astype(int).tolist())
    return pixels


def reference(folder, theme):
    rows = read(folder / "frames.json")
    assert [r["step"] for r in rows] == ["start", *REFERENCE, "red", "half", "clear"]
    assert read(folder / "color.json") == {"panel": True, "opacity": True}
    samples = {}
    for r in rows:
        name, scale = r["step"], r["scale"]
        assert ("Dark" in r["appearance"]) == (theme == "dark")
        assert r["presented"] == (name in REFERENCE)
        assert [round(v*255) for v in r["rgba"]] == COLORS.get(name, START)
        screen = frame(folder / f"{name}.png")
        assert screen.shape == (540*scale, 760*scale, 3)
        if name in REFERENCE:
            assert r["content"] == [*REFERENCE[name], 264, 216], r
            panel = frame(folder / f"{name}-panel.png")
            assert panel.shape == (242*scale, 290*scale, 3)
            swatch(screen, scale, name, native=True)
        else:
            samples[name] = preview(screen, scale, name)
    return dict(previews=samples, reduceTransparency=rows[0]["reduced"], scale=rows[0]["scale"])


def check_access(step, controls):
    dialogs = [c["name"] for c in controls if c["role"] == "dialog"]
    values = {c["name"]: c["value"] for c in controls if c["role"] == "slider"}
    focus = [c["name"] for c in controls if c["focused"]]
    target = "Tint"
    if step in PANELS:
        assert dialogs == ["Tint details"] and values == {"Glass strength": .5}
        target = "Done"
    elif step in EDIT:
        labels = ["Red", "Green", "Blue"] + ([] if step == "rgb" else ["Opacity"])
        assert dialogs == ["Tint"] and values == dict(zip(labels, COLORS.get(step, START))), (step, values)
        target = {"wrap-back": "Done", "green": "Green", "blue": "Blue", "clear": "Opacity",
                  "opacity": "Opacity", "half": "Opacity"}.get(step, "Red")
    else:
        assert not dialogs and not values, (step, controls)
        if step in ("dismiss", "origin", "outside"):
            target = "Details"
    assert focus == ([] if step == "start" else [target]), (step, focus, target)


def swatch(image, scale, step, native=False):
    # Measure the central horizontal and vertical runs of the 208-point-wide swatch.
    # This distinguishes it from the 280 x 140 preview even when the two overlap.
    x, y = PANELS[step]

    def span(line, center):
        mask = abs(line - np.array(START[:3])).max(axis=1) <= 2
        assert mask[center], (step, center, line[center])
        off = np.flatnonzero(~mask)
        left = int(off[off < center][-1])+1
        right = int(off[off > center][0])
        return left/scale, (right-left)/scale

    offset, h = (59, 90) if native else (41, 70)
    cx, cy = round((x+132)*scale), round((y+offset+h/2)*scale)
    left, width = span(image[cy], cx)
    top, height = span(image[:, cx], cy)
    assert abs(left-x-28) <= 1 and abs(width-208) <= 2, (step, left, width)
    assert abs(top-y-offset) <= 4 and abs(height-h) <= 2, (step, top, height)
    return [round(v, 2) for v in (left, top, width, height)]

def replay(folder, theme, platform, scale=None):
    history = {}
    if platform == "linux":
        history = {r["step"]: r["controls"] for r in read(folder / "tree.json")}
        assert list(history) == STEPS
    elif platform == "windows":
        states = read(folder / "observations.json")["states"]
        assert [s["state"] for s in states] == STEPS
        assert all(s["dpi"] == 96 and s["windows"] == 1 and s["size"] == [760, 540] for s in states)
        scale = 1
    else:
        conditions = read(folder / "conditions.json")
        scale = conditions["start.png"]["scale"]
    swatches, previews = {}, {}
    footer = {}
    for step in STEPS:
        name = step + ".png"
        image = frame(folder / name)
        if platform == "mac":
            desc = conditions[name]
            assert desc["scale"] == scale and desc["keyWindow"] and desc["applicationActive"], desc
            assert ("Dark" in desc["appearance"]) == (theme == "dark")
            image = image[int(32*scale):]
        assert image.shape == (540*scale, 760*scale, 3), (folder, step, image.shape)
        bg = [32, 33, 36] if theme == "dark" else [242, 243, 245]
        assert abs(image[10, 10] - np.array(bg)).max() <= 2, (step, image[10, 10])
        if history:
            check_access(step, history[step])
        if step in PANELS:
            swatches[step] = swatch(image, scale, step)
        else:
            pair = preview(image, scale, step)
            if step in ("start", "red", "half", "clear", "cancel", "accept", "undo", "rollback",
                        "cancel-button", "reset"):
                previews[step] = pair
            # The filled track of the fourth slider is absent in RGB mode.
            ink = image[int(357*scale):int(366*scale), int(92*scale):int(202*scale)].astype(int)
            blue = (ink[:, :, 2]-ink[:, :, 0] > 110).sum() / scale**2
            if step in ("edit", "red", "opacity", "saved"):
                assert blue >= 120, (step, blue)
            if step in ("cancel", "accept", "closed", "rgb", "clear", "cancel-button", "rollback"):
                assert blue <= 30, (step, blue)
        # Counters must change only on Done and the deliberate Reset click.
        region = image[int(495*scale):int(529*scale), int(288*scale):int(472*scale)]
        if step in ("start", "accept", "reset"):
            assert not any(np.array_equal(region, prev) for prev in footer.values()), (folder, step)
            footer[step] = region.copy()
        assert np.array_equal(region, list(footer.values())[-1]), (folder, step, "commit or reset count")
    result = dict(scale=scale, frames=len(STEPS), swatchRects=swatches, previews=previews)
    if platform == "mac":
        result["reduceTransparency"] = conditions["start.png"]["reduceTransparency"]
    if history:
        result["focus"] = {k: next((c["name"] for c in v if c["focused"]), None) for k, v in history.items()}
    return result


def verify(folder, platform):
    if platform == "swiftui":
        return {theme: reference(folder / theme, theme) for theme in THEMES}
    if platform == "linux":
        cases = [(f"x11/{s}", "light", s) for s in (1, 1.25, 1.5, 2)]
        cases += [(f"wayland/{t}/{s}", t, s) for t in THEMES for s in (1, 2)]
    else:
        cases = [(t, t, None) for t in THEMES]
    results = {}
    for path, theme, scale in cases:
        print(platform, path, flush=True)
        results[path] = replay(folder / path, theme, platform, scale)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    for name in ("linux", "desktop", "swiftui"):
        mode.add_argument("--" + name, type=Path)
    mode.add_argument("--write", action="store_true")
    args = parser.parse_args()
    if args.desktop:
        verify(args.desktop, "mac" if (args.desktop / "light/conditions.json").exists() else "windows")
    elif args.linux:
        verify(args.linux, "linux")
    elif args.swiftui:
        verify(args.swiftui, "swiftui")
    else:
        for name in ("swiftui", "windows", "mac", "linux"):
            results = verify(RECORD / name, name)
            path = RECORD / name / "results.json"
            if args.write:
                path.write_text(json.dumps(results, indent=2) + "\n")
            else:
                assert read(path) == results, path
