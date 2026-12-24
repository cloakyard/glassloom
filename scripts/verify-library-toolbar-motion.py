#!/usr/bin/env python3
"""Measure the face, chevron and outer rim in timestamped toolbar window crops."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/interaction/library-toolbar-motion"
RECIPE = json.loads((ROOT / "reference/interaction/toolbar-motion.json").read_text())
PHASES = [s["phase"] for s in RECIPE]
# Same command-relative sample times in both recordings. Never shift one trace to fit another.
GRID = np.arange(0, 251, 25)


def num(value):
    return round(float(value), 2)


def frames(directory, meta, pack):
    path = directory / "frames.npz"
    raw = directory / "frames.bgra"
    if raw.exists():
        image = np.fromfile(raw, dtype=np.uint8).reshape(-1, meta["height"], meta["width"], 4)
        rgb = image[:, :, :, 2::-1]
        if pack:
            np.savez_compressed(path, rgb=rgb)
    else:
        with np.load(path, allow_pickle=False) as data:
            rgb = data["rgb"]
    return rgb


def verify_selection(directory, meta):
    states = json.loads((directory / "observations.json").read_text())["states"]
    ocr = json.loads((directory / "readback.json").read_text())
    assert [s["state"] for s in states] == ["initial", "returned"], directory
    for state, selection in zip(states, ("Lake", "Lagoon")):
        name = state["state"]
        png = directory / (name + ".png")
        assert sha256(png.read_bytes()).hexdigest() == ocr[name]["sha256"], png
        assert "Selected: " + selection in ocr[name]["lines"] and "4 places" in ocr[name]["lines"], png
        with Image.open(png) as image:
            assert list(image.size) == meta["size"], png
        if "automation" in state:
            assert state["dpi"] == 96 and state["translation_px"] == [0, 0], state
            assert state["window"] == states[0]["window"], state
            button, = [c for c in state["automation"]["controls"] if c["name"] == "Next" and c["role"] == "Button"]
            x, y, w, h = button["rect"]
            assert meta["crop"] == [round(x+w/2)-28, round(y+h/2)-24], button


def measure(directory, theme, pack=False):
    meta = json.loads((directory / "timeline.json").read_text())
    verify_selection(directory, meta)
    scale = meta["scale"]
    assert scale in (1, 2) and meta["appearance"] == theme
    if "reduceMotion" in meta:
        assert not any(meta[k] for k in ("reduceMotion", "increaseContrast", "reduceTransparency")), directory
    if "clientAreaAnimation" in meta:
        assert meta["clientAreaAnimation"] is True, (directory, "Windows animations disabled")
    rgb = frames(directory, meta, pack)
    t = np.asarray(meta["frames_ms"])
    assert rgb.shape == (len(t), 48*scale, 56*scale, 3) and rgb.dtype == np.uint8, directory
    assert np.all(np.diff(t) > 0), directory
    commands = meta["commands"]
    assert [c["phase"] for c in commands] == PHASES, directory
    gray = rgb.mean(axis=3, dtype=np.float32)
    y, x = np.indices(gray.shape[1:])
    x = (x+.5)/scale - 28
    y = (y+.5)/scale - 24
    face = np.median(gray[:, (abs(x) >= 6) & (abs(x) < 10) & (abs(y) < 2)], axis=1)
    icon = (abs(x) < 10) & (abs(y) < 11)
    # Dark trough of the rim on the horizontal midline. A flat exterior gives no landmark.
    flank = np.mean(gray[:, abs(y[:, 0]) < 1, :], axis=1)
    track = (x[0] >= 14) & (x[0] <= 21)
    exterior = (x[0] >= 21) & (x[0] < 22)
    report, trace, crops = {}, {}, []
    for index, step in enumerate(commands):
        start = step["ms"]
        end = commands[index+1]["ms"] if index+1 < len(commands) else meta.get("end_ms", start + RECIPE[index]["hold"])
        assert end - start >= RECIPE[index]["hold"] - 5, (directory, step)
        within = np.flatnonzero((t >= start) & (t < end))
        assert len(within) and t[within[-1]] >= start + 100, (directory, step)
        # ScreenCaptureKit can stop delivering frames after a surface is unchanged.
        last = within[-1]
        settled = within[t[within] >= t[last]-75]
        frame = np.median(gray[settled], axis=0)
        glyph = icon & ((frame < 97) if theme == "light" else (frame > 161))
        assert glyph.any(), (directory, step, "missing chevron")
        line = np.median(flank[settled], axis=0)
        edge = np.argmin(line[track])
        rim = x[0, track][edge] if np.median(line[exterior]) - line[track][edge] >= 3 else None
        phase = step["phase"]
        report[phase] = dict(sample_count=len(within), last_offset_ms=num(t[last]-start), face=num(np.median(face[settled])),
                             right_rim_pt=None if rim is None else num(rim),
                             glyph_width_pt=num(x[glyph].max()-x[glyph].min()+1/scale),
                             glyph_height_pt=num(y[glyph].max()-y[glyph].min()+1/scale),
                             glyph_center_x_pt=num(x[glyph].mean()))
        # Hold the last observed image until a new one arrives. At startup a Windows
        # readback may first arrive after the away command.
        samples = np.maximum(0, np.searchsorted(t, start+GRID, side="right")-1)
        trace[phase] = [num(v) for v in face[samples]]
        crops.append(rgb[last])
    assert abs(report["away"]["face"] - report["returned"]["face"]) <= 2, directory
    half_release = rim_return = None
    if "os" in meta:
        release, returned = commands[-2:]
        start = release["ms"]
        held, rest = report["reenter"]["face"], report["release"]["face"]
        threshold = (held+rest)/2
        crossed = face <= threshold if held > rest else face >= threshold
        indices = np.flatnonzero((t >= start) & (t < returned["ms"]) & crossed)
        if len(indices):
            half_release = num(t[indices[0]]-start)
        positions = x[0, track][np.argmin(flank[:, track], axis=1)]
        goal = report["returned"]["right_rim_pt"]
        if goal is not None:
            # First presentation at the resting pixel that stays there through release.
            indices = np.flatnonzero((t >= start) & (t < returned["ms"]))
            mismatch = np.flatnonzero(positions[indices] != goal)
            first = mismatch[-1]+1 if len(mismatch) else 0
            if first < len(indices):
                rim_return = num(t[indices[first]]-start)
    return dict(states=report, face_trace=trace if "os" in meta else None,
                half_release_ms=half_release, rim_return_ms=rim_return, frames=len(t), max_sample_gap_ms=num(np.diff(t).max())), crops


def error(ref, candidate, readback):
    delta = [abs(ref["states"][s]["face"] - candidate["states"][s]["face"]) for s in PHASES]
    moving = ("press", "right", "reverse", "outside", "reenter", "release")
    diffs = [] if readback else [np.abs(np.array(ref["face_trace"][s]) - candidate["face_trace"][s]) for s in moving]
    return dict(settled_face_mae=num(np.mean(delta)), moving_face_mae=None if readback else num(np.mean(diffs)))


def verify_response(data, directory, theme):
    s = data["states"]
    assert s["press"]["face"] - s["hover"]["face"] >= 5, (directory, "press lift")
    assert abs(s["release"]["face"] - s["hover"]["face"]) <= 2, (directory, "release")
    assert abs(s["right"]["face"] - s["reverse"]["face"]) <= 5, (directory, "reversal")
    if theme == "dark":
        assert s["hover"]["face"] + 5 < s["outside"]["face"] < s["press"]["face"] - 5, directory
    rest, held = s["away"]["right_rim_pt"], s["press"]["right_rim_pt"]
    if rest is not None and held is not None:
        assert 0.5 <= held - rest <= 2.5, (directory, "rim displacement", rest, held)
        assert s["returned"]["right_rim_pt"] == rest, directory


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("directory", type=Path, nargs="?", default=ARCHIVE / "mac")
    platform = ap.add_mutually_exclusive_group()
    platform.add_argument("--windows", action="store_true")
    platform.add_argument("--linux", choices=("light", "dark"))
    ap.add_argument("--reference", type=Path, default=ARCHIVE / "mac")
    ap.add_argument("--before", action="store_true", help="measure the original toolbar response")
    ap.add_argument("--pack", action="store_true", help="pack Mac BGRA frames into lossless RGB archives")
    ap.add_argument("--strip", action="store_true", help="export a contact sheet in input phase order")
    ap.add_argument("--check-recorded", action="store_true")
    args = ap.parse_args()
    report = dict(sample_offsets_ms=GRID.tolist(), themes={})
    for theme in ([args.linux] if args.linux else ("light", "dark")):
        native = args.reference if args.windows or args.linux else args.directory
        candidate = args.directory / theme if args.windows else args.directory / theme / "gpui"
        reference, native_crops = measure(native / theme / "swiftui", theme, args.pack and not args.windows)
        if args.linux:
            results = {}
            for config in ("x11-1", "x11-2", "wayland-1", "wayland-2"):
                directory = args.directory / config
                measured, crops = measure(directory, theme)
                verify_response(measured, directory, theme)
                if args.strip:
                    Image.fromarray(np.concatenate(crops, axis=1)).save(directory / "phases.png")
                meta = json.loads((directory / "timeline.json").read_text())
                assert config == f"{meta['backend']}-{meta['scale']}", directory
                comparison = error(reference, measured, True)
                assert comparison["settled_face_mae"] < 6, (directory, comparison)
                results[config] = dict(glassloom=measured, comparison=comparison)
            report["themes"][theme] = dict(swiftui=reference, configurations=results)
            continue
        measured, crops = measure(candidate, theme, args.pack)
        if not args.before:
            verify_response(measured, candidate, theme)
            if not args.windows:
                assert all(measured["states"][s]["right_rim_pt"] is not None for s in PHASES), candidate
        if args.strip:
            Image.fromarray(np.concatenate(crops, axis=1)).save(candidate / "phases.png")
            if not args.windows:
                Image.fromarray(np.concatenate(native_crops, axis=1)).save(native / theme / "swiftui/phases.png")
        comparison = error(reference, measured, args.windows)
        if not args.before:
            assert comparison["settled_face_mae"] < 6, (candidate, comparison)
        report["themes"][theme] = dict(swiftui=reference, glassloom=measured, comparison=comparison)
    out = args.directory / "results.json"
    if args.check_recorded:
        assert json.loads(out.read_text()) == report, out
    else:
        out.write_text(json.dumps(report, indent=2) + "\n")
    print("Graded nine toolbar motion phases in light and dark in", args.directory)
    for theme, result in report["themes"].items():
        print(theme, result.get("comparison") or {k: v["comparison"] for k, v in result["configurations"].items()})


if __name__ == "__main__":
    main()
