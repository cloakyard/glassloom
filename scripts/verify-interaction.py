#!/usr/bin/env python3
"""Measure horizontal cross-sections in actual control frames, in logical points."""
import argparse
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image, ImageDraw, ImageFont

PHASES = ("rest", "held", "mid", "dragged", "released")


def cross_section(image, scale, center, dy, band, outer=False):
    x, y = center
    row = np.asarray(image.convert("RGB"), dtype=float)[round((y-dy)*scale)]
    if outer:
        left, right = (round((x+d)*scale) for d in (-24, 24))
        pixels = row[left:right]
        background = np.median(pixels[:round(4*scale)], axis=0)
        hits = np.where(np.max(np.abs(pixels-background), axis=1) > 15)[0]
        assert len(hits) and hits[0] > 0 and hits[-1] < len(pixels)-1, "Missing or clipped thumb"
        edges = (left+hits[0], left+hits[-1]+1)
    else:
        # Skip lettering and track dividers. Take the strongest rim gradient on each side.
        gradient = np.linalg.norm(np.diff(row, axis=0), axis=1)
        edges = []
        for sign in (-1, 1):
            left, right = sorted(round((x+sign*d)*scale) for d in band)
            index = left + np.argmax(gradient[left:right])
            assert gradient[index] > 5, "Missing rim at expected position"
            edges.append(index+1)
    return {"width": round(float(edges[1]-edges[0])/scale, 2),
            "centerX": round(float(sum(edges))/(2*scale), 2)}


def measure(root, source, control, scale, *, solid_slider=False):
    touch = source in ("standard", "reduced")
    if touch and control == "slider":
        reader = runpy.run_path(str(Path(__file__).with_name("sample-touch.py")))
    x = {"button": [160]*5, "selection": [76, 76, 160, 244, 244]} if touch else {
         "button": [180]*5, "selection": [127, 127, 180, 233, 233], "slider": [122, 122, 182, 245, 244]}
    band, dy = {"button": ((28, 82), 8), "selection": ((17, 63), 7), "slider": ((5, 38), 4)}[control]
    results, crops = {}, []
    for i, phase in enumerate(PHASES):
        frame = Image.open(root / source / f"{control}-{phase}.png")
        y = 39 if touch else {"button": 90, "selection": 170, "slider": 250}[control]
        if touch and control == "slider":
            # The fixture's midpoint is half of finger travel. The thumb can
            # trail it. Locate the rail end (or the opaque cap covering it)
            # on the centerline, then measure the rim on the original scanline.
            pixels = np.asarray(frame.convert("RGB"))
            line = pixels[y*scale-1:y*scale+2].mean(axis=0)
            cap = reader["solid_cap"](line, scale)
            if solid_slider or phase in ("rest", "released"):
                assert cap and 35 <= cap["widthPt"] <= 39, (source, phase, "Missing white slider cap", cap)
                cx = cap["centerPt"]
            else:
                assert cap is None, (source, phase, "Missing lifted slider", cap)
                cx = reader["slider_fill_end"](pixels, scale)
        else:
            cx = x[control][i]
        moving_picker = source == "standard" and control == "selection" and phase == "mid"
        if moving_picker:
            # On the 252 pt segmented track, first locate the shoulders
            # above the lettering between the two end segments' centers.
            # Compare their center with the ordinary rim scan below.
            shoulder = cross_section(frame, scale, (cx, y), 12, (17, 84))
            cx = shoulder["centerX"]
            assert 118 < cx < 202, ("Picker outside middle segment", shoulder)
        if source == "gpui":
            cx, bottom = map(float, (root/source/f"{phase}.center").read_text().split())
            y = frame.height/scale-bottom
        if source == "reduced" and control == "selection" and phase in ("mid", "dragged"):
            metrics = {"width": None, "centerX": None, "observation": "No traveling rim scored"}
        else:
            metrics = cross_section(frame, scale, (cx, y), dy, band, control == "slider" and not touch)
        if moving_picker:
            assert abs(metrics["centerX"] - cx) < 2, ("Picker rim disagrees with shoulders", shoulder, metrics)
            assert metrics["width"] > results["rest"]["width"] + 3, metrics
        if touch and control == "slider":
            assert abs(metrics["centerX"] - cx) < 2, (source, phase, "Slider rim disagrees with rail", cx, metrics)
            if solid_slider:
                metrics["whiteWidthPt"] = cap["widthPt"]
        if control == "button":
            rgb = np.array(frame.convert("RGB"))[round((y-4)*scale), round((cx+30)*scale)]
            metrics["fillRGB"] = list(map(int, rgb))
        results[phase] = metrics
        # Follow the thumb for the desktop comparison. Leave the entire segment track visible.
        center = cx if control == "slider" and not touch else (160 if touch else 180)
        span = 48 if control == "slider" and not touch else 145
        height = 12 if source == "gpui" else 31
        box = tuple(round(p*scale) for p in (center-span, y-height, center+span, y+height))
        crops.append(frame.crop(box).convert("RGB"))
    return results, crops


def sheet(rows, destination):
    font = ImageFont.load_default(size=17)
    small = ImageFont.load_default(size=14)
    image = Image.new("RGB", (5*232+16, 37+len(rows)*84), "#f7f8f5")
    draw = ImageDraw.Draw(image)
    for col, phase in enumerate(["Rest", "Held", "Moving", "Held at end", "Released"]):
        draw.text((8+232*col, 10), phase, font=font, fill="#172324")
    for i, (label, crops) in enumerate(rows):
        y = 37+i*84
        draw.text((8, y), label, font=small, fill="#172324")
        for col, crop in enumerate(crops):
            crop.thumbnail((228, 58), Image.Resampling.LANCZOS)
            image.paste(crop, (8+232*col+(228-crop.width)//2, y+20+(58-crop.height)//2))
    image.save(destination)


def verify(root, touch):
    sources = ("standard", "reduced") if touch else ("swiftui", "gpui")
    result, rows = {}, []
    for source in sources:
        cond = json.loads((root/source/"conditions.json").read_text())
        if source == "gpui":
            for entry in cond.values():
                assert entry["keyWindow"] and entry["applicationActive"] and not entry["reduceMotion"]
            cond = cond["slider-rest.png"]
        elif touch:
            assert cond["reduceMotion"] == (source == "reduced")
        else:
            assert cond["key"] and not cond["reduceMotion"] and cond["actions"] == 1 and cond["selection"] == 2
        assert not cond["increaseContrast"] and not cond["reduceTransparency"]
        result[source] = {}
        for control in (["slider"] if source == "gpui" else ["button", "selection", "slider"]):
            # The 27.x simulator retains a white slider under Reduce Motion.
            # The earlier archive lifted the slider even with motion reduced.
            solid = (source == "reduced" and control == "slider" and
                     cond["os"].removeprefix("Version ").startswith("27."))
            metrics, crops = measure(root, source, control, cond["scale"], solid_slider=solid)
            result[source][control] = metrics
            rows.append((f"{source.capitalize() if touch else {'gpui':'GPUI Metal','swiftui':'SwiftUI'}[source]}  /  {control}", crops))
            at = lambda p, k: metrics[p][k]
            assert abs(at("rest","width")-at("released","width")) <= 2, (source, control, metrics)
            if control != "button":
                assert at("released","centerX") > at("rest","centerX") + 45
            if touch and control == "slider":
                assert abs(at("held", "centerX") - at("rest", "centerX")) < 2, metrics
                assert at("held", "centerX") < at("mid", "centerX") < at("dragged", "centerX"), metrics
            if solid:
                for phase in ("held", "mid", "dragged"):
                    assert abs(at("rest", "width") - at(phase, "width")) <= 2, metrics
            elif source == "standard" or control == "slider":
                assert at("held","width") > at("rest","width")+3, (source, control, metrics)
            if source == "reduced" and control in ("button", "selection"):
                assert abs(at("rest", "width") - at("held", "width")) <= 2
            if source == "swiftui" and control == "button":
                assert abs(at("rest","width")-at("held","width")) <= 1
                assert np.mean(at("rest","fillRGB")) > np.mean(at("held","fillRGB"))+5
    if not touch:
        errors = {p: round(abs(result["swiftui"]["slider"][p]["width"]-result["gpui"]["slider"][p]["width"]), 2)
                  for p in PHASES}
        assert max(errors.values()) <= 4, errors
        result["sliderWidthErrorPt"] = errors
    (root/"results.json").write_text(json.dumps(result, indent=2)+"\n")
    sheet(rows, root/"comparison.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["touch", "pointer"])
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    verify(args.directory, args.mode == "touch")
