#!/usr/bin/env python3
"""Grade Linux desktop changes against native references, host events and AT-SPI."""
import argparse
from functools import lru_cache
from hashlib import sha256
from itertools import groupby, product
import json
from pathlib import Path
import re

import numpy as np
from PIL import Image

from fixture import capsule_geometry, capsule_masks, center_y, read_rgb

MAC = Path(__file__).resolve().parents[1]/"evidence/macos/contrast"
PRESETS = ("clear", "regular", "frosted")
ACTIVE = (*PRESETS, "edited-high", "edited", "standard", "restored")
FOCUS = tuple(f"{state}-{name}" for name in ("clear", "frosted", "regular")
              for state in ("inactive", "standard", "repeated", "returned"))
GROUPS = ("bare", "group", "group-edited", "group-inactive", "group-inactive-standard",
          "group-standard-edited", "group-standard", "group-restored")
SHAPE = ("shaped-regular", "shaped-frosted", "shaped-clear")
BEND = ("tuned-clear", "unbent-clear", "disabled-clear", "rebound-clear", "reset-clear")
MATERIAL = (*ACTIVE, *FOCUS, *GROUPS, *SHAPE, *BEND)
BASELINE = MAC.parents[1]/"interaction/desktop-preferences/baseline"
DRAG = ("held", "contrast", "edited-high", "edited", "again", "still", "reverse", "returned",
        "resumed", "edited-restored", "restored", "released")
# Exclude text outside the lens, including the slider's per-paint trace tag.
CROPS = {"material": (220, 74, 480, 226), "switch": (144, 76, 216, 124),
         "slider": (96, 68, 272, 116)}


def collect(folder, scale, study, names):
    box = tuple(x * scale for x in CROPS[study])
    frames = []
    for name in names:
        with Image.open(folder/f"{name}.png") as image:
            size = (700, 364) if study == "material" else (360, 200)
            assert image.size == tuple(x * scale for x in size), (folder, name, image.size)
            frames.append(np.asarray(image.crop(box).convert("RGB")))
    strip = np.vstack(frames)
    log = (folder/"window.log").read_text()
    if study == "material":
        focus = (folder/"focus.trace").read_text().splitlines()
        renders = re.findall(r"^desktop contrast=(\w+) dark=(\w+)$", log, re.M)
        return strip, dict(focus=focus, renders=renders)
    changes = (re.findall(r"^switch change (.+)$", log, re.M) if study == "switch" else
               re.findall(r"^slider-trace \d+ value \d+ (.+)$", log, re.M))
    return strip, dict(changes=changes, states=json.loads((folder/"preferences.json").read_text()))


@lru_cache(None)
def references(theme, scale):
    # Register at native resolution, then area-average the 2× specimen for 1×.
    def registered(bare, frame):
        cy = round(center_y(bare, frame))
        crop = Image.fromarray(frame[cy-80:cy+80, 452:948].astype(np.uint8))
        resized = crop.resize((248*scale, 80*scale), Image.Resampling.BOX)
        return np.array(resized, dtype=np.int16)

    bare = read_rgb(MAC/"increased"/theme, "steps-backdrop")
    targets = {style: registered(bare, read_rgb(MAC/"increased"/theme, f"steps-swiftui-{style}"))
               for style in PRESETS}
    activation = MAC.parent/"activation"/theme
    clear = registered(read_rgb(activation, "steps-backdrop-inactive"),
                       read_rgb(activation, "steps-swiftui-clear-inactive"))
    _, masks = capsule_masks(clear, 40*scale, scale=scale)
    return targets, clear, masks


def errors(actual, expected, masks):
    delta = abs(actual-expected)
    return {k: round(float(delta[mask].mean()), 3) for k, mask in masks.items()}


def inactive(frames, theme, scale):
    # The high-contrast inactive steps survive in the lossless contact
    # sheet. Reproduce fixture.preset_sheet's crop and filter before grading.
    sheet = read_rgb(MAC/"metal/focus", theme)
    y, x = np.indices((82, 232)) + .5
    dx, dy = abs(x*260/232-130), abs(y*92/82-46)
    r = np.hypot(np.maximum(dx-86, 0), dy)
    masks = {"interior": (r < 35) & ((dx > 55) | (dy > 14)), "rim": (r >= 35) & (r < 38)}
    scores = {}
    for i, name in enumerate(PRESETS):
        crop = frames["inactive-"+name][30*scale:122*scale]
        image = Image.fromarray(crop.astype(np.uint8)).resize((232, 82), Image.Resampling.LANCZOS)
        top = 34 + i*94
        target = sheet[top:top+82, 568:800]
        metal = sheet[top:top+82, 808:1040]
        scores[name] = errors(np.array(image, dtype=np.int16), target, masks)
        previous = errors(metal, target, masks)
        if theme == "dark" and name == "regular":
            assert scores[name]["interior"] < previous["interior"] * .5, scores
        assert scores[name]["interior"] < 5 and scores[name]["rim"] < 9, scores
    return scores


def material(frames, row, theme, scale):
    dark = str(theme == "dark").lower()
    # Launch high, then toggle back and forth at rest, on each inactive
    # preset and once with the edited groups. No wrong first draw is allowed.
    changes = [tuple(k) for k, _ in groupby(row["renders"])]
    assert changes == [("true", dark)] + [("false", dark), ("true", dark)] * 5, changes
    for name, line in zip((*FOCUS, *GROUPS, *SHAPE, *BEND), row["focus"], strict=True):
        if name in FOCUS:
            active = name.startswith("returned-")
        else:
            active = not name.startswith(("group-inactive", "unbent-", "disabled-", "rebound-"))
        strength = {"clear": 0, "frosted": 100}.get(name.split("-")[-1], 50)
        expected = f"{name} fixture strength={strength} active={str(active).lower()} scale={scale} "
        assert line == expected + f"bare={str(name == 'bare').lower()} dark={dark}", line

    targets, clear, masks = references(theme, scale)
    baseline = read_rgb(BASELINE, f"{theme}-{scale}-material")
    before = dict(zip(ACTIVE, np.split(baseline, len(ACTIVE))))
    current = {k: frames[k][36*scale:116*scale, 6*scale:254*scale] for k in (*ACTIVE, *SHAPE, *BEND)}
    np.testing.assert_array_equal(before["frosted"], current["frosted"])
    # The old strips predate the standard Regular shoulder correction.
    # Only its outer 2 pt and half a pixel of coverage may have changed.
    _, _, distance = capsule_geometry(clear, 40*scale, scale=scale)
    fixed = (distance < -2) | (distance > .5/scale)
    for k in ("standard", "edited"):
        np.testing.assert_array_equal(before[k][fixed], current[k][fixed], err_msg=f"unexpected {k} change")
    # Clear keeps the same diffuse material in both modes. The standard
    # activation study supplies an independent full-resolution reference.
    unbent = errors(current["unbent-clear"], clear, masks)
    restored = errors(current["rebound-clear"], clear, masks)
    assert restored["rim"] < unbent["rim"] * .6 and restored["interior"] < unbent["interior"], (unbent, restored)
    scores = {"inactive": inactive(frames, theme, scale), "active": {}, "before": {},
              "continuous": {}, "inactive_clear": {"unbent": unbent, "restored": restored}}
    for name, reference in targets.items():
        scores["before"][name] = errors(before[name], reference, masks)
        new = scores["active"][name] = errors(current[name], reference, masks)
        shaped = scores["continuous"][name] = errors(current["shaped-"+name], reference, masks)
        # Continuous and circular ends have different highlights. Grade
        # each against SwiftUI independently so either can improve.
        continuous_limit = {"clear": 8, "regular": 6.5, "frosted": 6}[name]
        assert shaped["interior"] < 4 and shaped["rim"] < continuous_limit, scores
        if name == "clear":
            assert new["rim"] < (5.5 if scale == 1 else 3) and new["interior"] < 1.25, scores
        elif name == "regular":
            assert new["rim"] < 5.25 and new["interior"] < (1.5 if theme == "dark" else 3.5), scores
    return scores


def group_geometry(frames, scale):
    # Each center and each gap must stay inside the shared contour. Sample
    # outside the shoulders too, so a filled bounding box cannot pass.
    members = [(-64, -38), (-12, -38), (-78, 38), (-42, 38), (4, 38), (66, -46), (66, 0), (66, 46)]
    joins = [(-38, -38), (-62, 38), (-16, 38), (66, -23), (66, 23)]
    outside = [(-38, -59), (-16, 59), (85, -23), (85, 23), (0, 0), (38, 0)]
    for key in GROUPS[1:]:
        diff = abs(frames[key] - frames["bare"]).max(axis=-1)
        for x, y in members + joins + outside:
            # A flat portion of the diffuse face can match the backdrop at
            # an individual pixel. Use an area within each circle or gap.
            radius = 6 if (x, y) in members else 1
            patch = diff[(y+76-radius)*scale:(y+76+radius)*scale,
                         (x+130-radius)*scale:(x+130+radius)*scale]
            if (x, y) in outside:
                assert not patch.any(), (key, x, y, "outside")
            else:
                assert patch.mean() > 2, (key, x, y, "missing glass")


def grade(study, frames, row, theme, scale):
    def same(a, *others):
        for b in others:
            np.testing.assert_array_equal(frames[a], frames[b], err_msg=f"{study} {a} vs {b}")

    def different(a, b):
        # On the slider grade the thumb itself, independently of the strength preview.
        error = abs(frames[a] - frames[b])
        if study == "material":
            # Ignore the surrounding chart. Every group must respond, even
            # when an adjacent group has a much larger contrast change.
            boxes = ([(44, 16, 140, 60), (34, 92, 150, 136), (176, 10, 216, 142)]
                     if a.startswith("group") else [(6, 38, 254, 114)])
            for x, y, right, bottom in boxes:
                area = error[y*scale:bottom*scale, x*scale:right*scale]
                assert area.mean() > 1 and (area.max(2) > 3).mean() > .04, (a, b, x, y)
            return
        if study == "slider":
            error = error[:, 124*scale:169*scale]
        assert error.mean() > 2, (study, a, b, error.mean())

    if study == "material":
        same("regular", "edited-high", "restored")
        different("standard", "edited")
        different("standard", "regular")
        for name in PRESETS:
            same(name, "returned-"+name)
            same("inactive-"+name, "repeated-"+name)
            different(name, "inactive-"+name)
            # Native inactive Clear keeps its standard diffuse treatment.
            (same if name == "clear" else different)("inactive-"+name, "standard-"+name)
        same("group", "group-edited", "group-restored")
        different("group", "group-inactive")
        different("group-inactive", "group-inactive-standard")
        different("group-standard", "group-standard-edited")
        same("clear", "tuned-clear", "reset-clear")
        same("unbent-clear", "disabled-clear")
        same("inactive-clear", "rebound-clear")
        group_geometry(frames, scale)
        return material(frames, row, theme, scale)

    switch = study == "switch"
    assert row["changes"] == (["true"] if switch else ["75", "30", "75"]), row
    assert [s["frame"] for s in row["states"]] == list(DRAG), row
    for state in row["states"]:
        if switch:
            assert state["value"] is (state["frame"] == "released"), state
        else:
            expected = 30 if state["frame"] == "reverse" else 75
            assert state["value"] == expected and state["focused"], state
    same("contrast", "edited-high", "again", "resumed")
    same("held", "restored")
    same("edited", "edited-restored")
    same("still", "returned")
    different("held", "edited")
    different("held", "contrast")
    different("still", "reverse")
    different("held", "released")
    # The reduced switch drops its lens. The slider keeps its static held shape.
    (different if switch else same)("contrast", "still")


def verify(source, output, recorded):
    if not recorded:
        output.mkdir(parents=True, exist_ok=True)
    index = output/"results.json"
    rows = json.loads(index.read_text()) if recorded else {}
    maxima = {}
    for theme, backend, scale, study in product(("light", "dark"), ("x11", "wayland"), (1, 2), CROPS):
        key = f"{theme}/{backend}-{scale}/{study}"
        names = MATERIAL if study == "material" else DRAG
        # Keep a single lossless strip per pair. Each backend has to reproduce it.
        stem = f"{theme}-{scale}-{study}"
        if not recorded:
            pixels, data = collect(source/key, scale, study, names)
            if backend == "x11":
                Image.fromarray(pixels).save(output/f"{stem}.png", optimize=True)
            rows[key] = dict(rgb=sha256(pixels).hexdigest(), **data)
        row = rows[key]
        strip = read_rgb(output, stem)
        assert sha256(strip.astype(np.uint8)).hexdigest() == row["rgb"], (key, "desktop pixels")
        left, top, right, bottom = CROPS[study]
        assert strip.shape == ((bottom-top)*scale*len(names), (right-left)*scale, 3), key
        frames = dict(zip(names, np.split(strip, len(names))))
        try:
            scores = grade(study, frames, row, theme, scale)
        except AssertionError as e:
            raise AssertionError(key) from e
        if scores:
            if recorded:
                assert row["errors"] == scores, key
            row["errors"] = scores
            for renderer, presets in scores.items():
                for style, regions in presets.items():
                    key = style if renderer == "inactive_clear" else renderer
                    maxima[key] = max(maxima.get(key, 0.), *regions.values())
    # The showcase reads this order to crop each state by name.
    layout = output/"frames.json"
    order = dict(baseline=list(ACTIVE), material=list(MATERIAL), drag=list(DRAG))
    if recorded:
        assert json.loads(layout.read_text()) == order, layout
    else:
        index.write_text(json.dumps(rows, indent=2)+"\n")
        layout.write_text(json.dumps(order, indent=2)+"\n")
    print(f"{len(rows)} Linux preference windows passed. Worst regional RGB MAE vs SwiftUI out of 255", maxima)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check-recorded", action="store_true")
    mode.add_argument("--output", type=Path)
    args = parser.parse_args()
    verify(args.directory, args.output or args.directory, args.check_recorded)
