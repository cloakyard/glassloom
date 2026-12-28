#!/usr/bin/env python3
"""Recheck static Text accessibility, pixels, inherited metrics and browser behavior."""
import argparse
import csv
from hashlib import sha256
from itertools import product, takewhile
import json
from pathlib import Path
import runpy
import sys

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
WIN = runpy.run_path(str(HERE / "verify-windows-library.py"))
LIB = WIN["NAV"]
REF = LIB["ARCHIVE"]
PROOF = HERE.parent / "evidence/verification/text"
TYPE = PROOF.parent / "typography"
KEYS = LIB["STATES"]


def read(path):
    return json.loads(path.read_bytes())


def image(path, scale, cropped=False):
    with Image.open(path) as frame:
        if not cropped:
            frame = frame.crop(tuple(v*scale for v in (205, 72, 450, 116)))
        return np.asarray(frame.convert("RGB"))


def pack(source, dest, theme, engine):
    # Check the original rendered windows and Vision receipts before saving
    # just the two text rows and the corresponding AT-SPI observations.
    LIB["grade"](source, theme, engine, require_readback=True)
    info = read(source / "observations.json")
    ocr = read(source / "readback.json")
    frames = []
    for row in info["states"]:
        frame = image(source / (row["state"] + ".png"), int(row["scale"]))
        frames.append(frame)
        del row["buttons"]
        row.update(readback=ocr[row["state"]], rgb=sha256(frame.tobytes()).hexdigest())
    info["adapter"] = [line.strip() for line in (source / "vulkan.txt").read_text().splitlines()
                       if line.strip().startswith(("deviceName", "driverInfo"))]
    dest.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.vstack(frames)).save(dest.with_suffix(".png"))
    dest.with_suffix(".json").write_text(json.dumps(info, separators=(",", ":"))+"\n")


def measure(frame, scale, theme):
    assert frame.shape == (44*scale, 245*scale, 3)
    bg = frame[0, 0].astype(float)
    assert (bg.min() > 230 if theme == "light" else bg.max() < 50)
    mask = abs(frame - bg).mean(axis=2) > 55
    # A descender in "Lagoon" can extend one pixel into the second line
    # box. Find the actual gap instead of dropping the descender.
    blanks = np.flatnonzero(~mask.any(1))
    assert blanks.size
    gap = min(blanks, key=lambda y: abs(y-28*scale))
    assert abs(gap - 28*scale) <= 2*scale, "merged lines"

    def luminance(color):
        v = color / 255
        return .05 + np.dot(np.where(v < .04045, v/12.92, ((v+.055)/1.055)**2.4), [.2126, .7152, .0722])

    bounds = []
    contrast = []
    for lo, hi in ((0, gap), (gap, len(mask))):
        y, x = np.where(mask[lo:hi])
        assert len(x) > 35*scale**2
        bounds.append([x.min(), y.min()+lo, x.max()-x.min()+1, y.max()-y.min()+1])
        pixels = frame[y+lo, x].astype(float)
        ink = pixels[abs(pixels-bg).sum(axis=1).argmax()]
        ratio = luminance(ink) / luminance(bg)
        contrast.append(max(ratio, 1/ratio))
    assert min(contrast) >= 4.5
    return np.asarray(bounds) / scale, min(contrast)


def accessible(row, labels, platform):
    if platform == "windows":
        focus = row["automation"]["focused"]["role"]
        nodes = [dict(names=[n["name"]], rect=n["rect"]) for n in row["automation"]["controls"]
                 if n["role"] == "Text" and n["enabled"]]
        assert focus in ("Edit", "Tree")
    else:
        nodes = row["text"]
        assert row["focusedRole"] in {
            "swiftui": ("AXTextField", "AXOutline"), "gpui": ("AXWindow",),
            "linux": ("entry", "tree", "tree item"),
        }[platform]
    for label, top, height in zip(labels, (76, 100), (24, 16), strict=True):
        node, = [n for n in nodes if label in n["names"]]
        x, y, w, h = node["rect"]
        assert [x, y, h] == [214, top, height]
        if platform != "swiftui":
            assert w == row["size"][0] - 238
    if platform == "linux":
        assert row["readback"]["lines"] == labels


def browser(report, engine, theme):
    assert (report["engine"], report["theme"]) == (engine, theme)
    assert report["os"] and report["version"] and report["module"].startswith("glassloom-")
    s = report["excerpt"]
    assert s["selected"] == "The first light reaches the ridge before it touches the water. שמים"
    assert int(s["styles"][0]) >= 600 and s["styles"][1] == "italic"
    assert s["large"]["font"] == 2 * s["wide"]["font"] == 32
    assert s["large"]["lines"] > s["narrow"]["lines"] > s["wide"]["lines"]
    assert s["truncated"]["lines"] == 1
    for name in ("wide", "narrow", "truncated", "large"):
        assert s[name]["animations"] == 0
        assert s[name]["ellipsis"] == s[name]["overflow"] == (name == "truncated")


def compare(rows, frames, theme, platform, scale, native=None):
    errors, ratios, metrics = [], [], {}
    for state, row, frame in zip(KEYS, rows, frames, strict=True):
        assert row["state"] == state
        filtered = state in {"filtered", "tab", "pine", "restored", "wide-again"}
        labels = ["Selected: " + KEYS[state], "1 place" if filtered else "4 places"]
        if platform == "web":
            assert row["ax"] == f'- article: "{labels[0]} {labels[1]}"'
        else:
            accessible(row, labels, platform)
        if platform == "linux":
            assert row["scale"] == scale and row["rgb"] == sha256(frame.tobytes()).hexdigest()
        metrics[state], ratio = measure(frame, scale, theme)
        ratios.append(ratio)
        if native is not None:
            errors.append(abs(metrics[state]-native[state]))
    if native is None:
        return metrics
    maximum = np.max(errors, axis=0)
    assert maximum.max() <= (1 if platform in ("web", "gpui") else 5), (platform, theme, maximum)
    return dict(heading=maximum[0].tolist(), count=maximum[1].tolist(), minimumContrast=round(float(min(ratios)), 2))


def sizing():
    with (TYPE / "native/reference.txt").open() as source:
        assert next(source).startswith("Version 27.")
        roles = {r["role"]: (float(r["preferred_pt"]), float(r["advance_pt"]))
                 for r in takewhile(lambda item: item["role"] != "mini", csv.DictReader(source))}
    assert len(roles) == 11
    glyphs = runpy.run_path(str(TYPE / "desktop/check.py"))
    for os, path in (("mac", "native/layout"), ("windows", "desktop/windows-layout"),
                     ("ubuntu", "desktop/ubuntu-layout")):
        glyphs["check"](TYPE / f"desktop/{os}-glyphs.csv")
        keys = set(product(roles, (1., 1.25, 2.)))
        with (TYPE / (path + ".csv")).open() as source:
            for row in csv.DictReader(source):
                role, scale = row["role"], float(row["scale"])
                keys.remove((role, scale))
                size, advance = roles[role]
                assert float(row["font_size"]) == size * scale
                display = float(row["display"])
                assert display == (2 if os == "mac" else 1)
                for key in ("inherited", "emphasis", "label", "fallback", "pair", "wrap"):
                    height = float(row[key])
                    lines = round(height / (scale*advance)) if key == "wrap" else (2 if key == "pair" else 1)
                    assert lines > 0 and abs(height - lines*advance*scale)*display < 1
        assert not keys


def widths(rows):
    controls = read(REF / "light/swiftui/observations.json")["states"]
    widths = {c["names"][0]: c["rect"][2] for row in controls for c in row["text"]
              if c["names"] and (c["names"][0].startswith("Selected: ") or c["names"][0] in ("1 place", "4 places"))}
    assert len(widths) == 7
    measured = {}
    for r in rows:
        family, label = r["family"], r["text"]
        assert r["runs"] == "1" and r["size"] == ("20" if label.startswith("Selected:") else "13")
        assert r["same_face"] == ("false" if family == "Nimbus Sans" else "true")
        assert label not in measured.setdefault(family, {})
        measured[family][label] = float(r["width"])
    assert measured[".SystemUIFont"] == measured["DejaVu Sans"]
    assert all(set(values) == set(widths) for values in measured.values())
    for text, ref in widths.items():
        before = abs(measured["DejaVu Sans"][text] - ref)
        after = abs(measured["Nimbus Sans"][text] - ref)
        assert after <= 5
        if text.startswith("Selected: "):
            assert after < before


def verify(linux, web, capture=None):
    sizing()
    with (PROOF / "widths.csv").open() as f:
        widths(csv.DictReader(f))
    results = {}
    for theme in ("light", "dark"):
        report = results[theme] = {}
        source = REF / theme / "swiftui"
        for platform in ("swiftui", "gpui"):
            folder = REF / theme / platform
            LIB["grade"](folder, theme, platform, require_readback=True)
            rows = read(folder / "observations.json")["states"]
            frames = (image(folder / (s+".png"), 2) for s in KEYS)
            if platform == "swiftui":
                native = compare(rows, frames, theme, platform, 2)
            else:
                report["macOS"] = compare(rows, frames, theme, platform, 2, native)
        if theme == "light":
            folder = REF / "windows/light"
            summary = WIN["navigation"](folder, source, read(folder/"readback.json"), read(source/"readback.json"))
            assert summary == read(folder/"results.json")
            rows = read(folder / "observations.json")["states"]
            frames = (image(folder / (s+".png"), 1) for s in KEYS)
            report["windows"] = compare(rows, frames, theme, "windows", 1, native)
        for engine in LIB["LINUX"]:
            path = linux / theme / engine
            if capture:
                pack(capture / theme / engine, path, theme, engine)
            data = read(path.with_suffix(".json"))
            assert data["appearance"] == theme and data["backend"] == engine.split("-")[0]
            assert any("llvmpipe" in line for line in data["adapter"])
            LIB["check_linux_focus"](data["states"])
            scale = int(engine[-1])
            with Image.open(path.with_suffix(".png")) as strip:
                frames = np.vsplit(np.asarray(strip), len(KEYS))
            report[engine] = compare(data["states"], frames, theme, "linux", scale, native)
            earlier = LIB["grade"](REF/"linux"/theme/engine, theme, engine, require_readback=True)
            old = np.array([earlier["detail_ink_pt"][s][2] for s in KEYS])
            errors = abs(old - [native[s][0,2] for s in KEYS])
            assert max(errors) >= 25
            report[engine]["previousHeadingWidth"] = float(max(errors))
        for engine in ("chromium", "webkit", "firefox"):
            folder = web / engine / theme
            data = read(folder / "events.json")
            browser(data, engine, theme)
            frames = []
            for row in data["rows"]:
                assert row["image"] in KEYS
                path = folder / (row["image"] + ".png")
                assert sha256(path.read_bytes()).hexdigest() == row["sha256"]
                frames.append(image(path, 2, cropped=True))
            report[engine] = compare(data["rows"], frames, theme, "web", 2, native)
    return results


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without Python optimization so the comparisons are enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, help="pack fresh Linux light and dark runs into a replay subdirectory")
    parser.add_argument("--web", type=Path, default=PROOF / "web")
    args = parser.parse_args()
    linux = args.capture / "replay" if args.capture else PROOF / "linux"
    result = verify(linux, args.web, args.capture)
    if args.capture:
        (linux / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    elif args.web == PROOF / "web":
        assert result == read(linux / "results.json")
    print("Text · 442 rendered lines in 221 states against 26 SwiftUI frames")
