"""Shared phase measurements and the Mac toolbar texture fixtures."""
import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image

from toolbar_metrics import LAYOUTS, lane, rim_samples


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "evidence/interaction/refraction"
with (ROOT / "reference/groups/texture.csv").open() as f:
    CASES = list(csv.DictReader(f))
NAMES = [c["name"] for c in CASES]
SIZE = 640
COLUMNS = 6


def displacement_profile(frames, x, y, bare_y, side):
    """Read from the interior outward, return depths in order from the rim inward."""
    if len(frames) not in (16, 32) or side not in (-1, 1):
        raise ValueError("Expected one complete period and a left or right edge")
    wave = np.exp(2j*np.pi*np.arange(len(frames))/len(frames))

    def phase(row):
        rgb = frames[:, row, x].astype(float)
        signal = wave @ (rgb[..., 0] - rgb[..., 2])
        if np.any(abs(signal) <= 120):
            raise ValueError("Insufficient stripe contrast for displacement")
        return signal

    # At the very edge the bend can exceed half a period. Unwrap from
    # the weakly refracting interior before orienting both sides inward.
    angle = np.unwrap(np.angle(phase(y) * phase(bare_y).conj()))
    return (angle * (-side*32/(2*np.pi)))[::-1]


def images(folder):
    # Store only the square specimen, dropping title bar margins. WebP is lossless.
    atlas = folder / "frames.webp"
    if not atlas.exists() or any(p.stat().st_mtime > atlas.stat().st_mtime for p in folder.glob("*.png")):
        sheet = Image.new("RGB", (COLUMNS*SIZE, ((len(CASES)+COLUMNS-1)//COLUMNS)*SIZE))
        for i, name in enumerate(NAMES):
            with Image.open(folder/(name+".png")) as im:
                assert im.width in (896, 900) and im.height >= SIZE
                sheet.paste(im.crop((im.width//2-320, 0, im.width//2+320, SIZE)), (i%COLUMNS*SIZE, i//COLUMNS*SIZE))
                if i == 0:
                    profile = im.info["icc_profile"]
                assert profile == im.info["icc_profile"], name
        sheet.save(atlas, lossless=True, method=2, icc_profile=profile)
    with Image.open(atlas) as im:
        a = np.asarray(im)
        return a.reshape(-1, SIZE, COLUMNS, SIZE, 3).transpose(0, 2, 1, 3, 4).reshape(-1, SIZE, SIZE, 3)[:len(CASES)], im.info["icc_profile"]


def conditions(folder, theme, native=None):
    info = json.loads((folder/"conditions.json").read_text())
    if native is None:
        assert info["dark"] == (theme == "dark") and info["key"] and info["scale"] == 2
        assert not any(info[k] for k in ("reduceMotion", "reduceTransparency", "increaseContrast"))
        return info
    assert set(info) == {n+".png" for n in NAMES}
    for state in info.values():
        assert state["applicationActive"] and state["keyWindow"]
        assert state["appearance"] == ("NSAppearanceNameDarkAqua" if theme == "dark" else "NSAppearanceNameAqua")
        assert all(state[k] == native[k] for k in ("os", "scale", "reduceMotion", "increaseContrast", "reduceTransparency"))


def masks(gaps):
    y, x = np.ogrid[:SIZE, :SIZE]
    face = np.zeros((SIZE, SIZE), dtype=bool)
    rim, icons = face.copy(), face.copy()
    for row, sizes in enumerate(LAYOUTS):
        cy = row*160 + 80
        for offset, radius in zip(lane(sizes, gaps, 2)[0], sizes):
            dx, dy = x-320-offset+.5, y-cy+.5
            face |= (dx**2 + dy**2 < (radius-4)**2) & ((abs(dx)>10) | (abs(dy)>10))
            icons |= (abs(dx) < 2) & (abs(dy) < 2)
        for yy, xx, _ in rim_samples(sizes, gaps, outer_only=True):
            rim[cy+yy, 320+xx] = True
    return face, rim, icons


def displacement(frames):
    # The first harmonic of red minus blue gives stripe phase. Start inside the
    # face, where the bend is small, and unwrap toward the edge across one period.
    assert [int(c["offset_pt"]) for c in CASES[:16]] == list(range(0, 32, 2))
    profiles = []
    for row, sizes in enumerate(LAYOUTS):
        offsets = lane(sizes, 8, 2)[0]
        for side, index in ((-1, 0), (1, 2)):
            x = 320 + offsets[index] + side*(sizes[index]-np.arange(20, 0, -1)) - int(side < 0)
            # Sample centers at 9.75, 9.25, ... 0.25 pt inward from the exposed edge.
            profiles.append(displacement_profile(frames[:16], x, row*160+80, 324, side))
    return np.array(profiles)


def mae(a, b):
    return round(float(np.mean(abs(a.astype(float)-b))), 3)


def check_phase(reference):
    # Check an uncovered line in the third lane, clear of window controls on either axis.
    for i, case in enumerate(CASES):
        if case["palette"] == "pair":
            width = int(case["stripe_width_pt"])*2
            orange = ((np.arange(SIZE)-int(case["offset_pt"])*2)//width) % 2 == 0
            assert np.array_equal(reference[i, 324, :, 0] > 150, orange), case


def compare_scale(render, theme, factor=None, edge=None):
    """Offscreen, at fixed coordinates. Keep the three held-out patterns separate."""
    results = {}
    for mode in ("texture", "texture-vertical"):
        folder = BASE/mode/theme/"swiftui"
        conditions(folder, theme)
        native, _ = images(folder)
        vertical = mode.endswith("vertical")
        if vertical:
            native = native.swapaxes(1, 2)
        assert mae(native[0], native[-1]) < .5
        check_phase(native)
        target = displacement(native)
        results[mode] = {}
        profiles = {"default": 1.}
        if factor is not None:
            profiles["edited"] = factor
        for name, scale in profiles.items():
            blends = edge if name == "edited" and edge is not None else (0., 0.)
            actual = np.empty_like(native)
            for i, case in enumerate(CASES):
                # Replicate only the exposed scanline. No glass pixels from
                # SwiftUI enter the render. Keep the display RGB of the probe.
                row = Image.fromarray(native[i, 324:325]).convert("RGBA")
                panel = row.resize((SIZE, 160), Image.Resampling.NEAREST)
                if vertical:
                    panel = panel.transpose(Image.Transpose.TRANSPOSE)
                gaps = int(case["gap"]), int(case["second_gap"])
                for j, sizes in enumerate(LAYOUTS):
                    pixels = render(panel, panel.height/2, .5, scale=2, vertical=vertical,
                                    group=(3, gaps, 32), diameters=sizes, group_refraction_scale=scale,
                                    group_edge=blends)
                    actual[i, j*160:(j+1)*160] = pixels.swapaxes(0, 1) if vertical else pixels
            assert np.array_equal(actual[0], actual[-1])
            assert mae(actual[:, 324], native[:, 324]) < 1
            bend = abs(displacement(actual) - target)
            report = dict(bend_mae_pt=round(float(bend.mean()), 3), bend_max_pt=round(float(bend.max()), 3),
                          layout_mae_pt=bend.reshape(len(LAYOUTS), -1).mean(axis=1).round(3).tolist())
            if edge is not None or factor is None:
                outer = bend[:, :4]
                report["outer_2pt"] = dict(mae_pt=round(float(outer.mean()), 3),
                                          max_pt=round(float(outer.max()), 3),
                                          layout_mae_pt=outer.reshape(len(LAYOUTS), -1).mean(axis=1).round(3).tolist())
            for pattern in ("w16", "w10", "w20", "color"):
                ids = [i for i, n in enumerate(NAMES) if n.startswith(pattern+"-")]
                case = CASES[ids[0]]
                face, rim, _ = masks((int(case["gap"]), int(case["second_gap"])))
                scores = {}
                for label, mask in (("face", face), ("rim", rim)):
                    a, b = (frames[ids][:, mask].astype(float) for frames in (native, actual))
                    scores[label] = dict(rgb_mae=mae(a, b), change_mae=mae(np.diff(a, axis=0), np.diff(b, axis=0)))
                report[pattern] = scores
            results[mode][name] = report
    return results


def check_displacement(render, theme):
    """The reflection should not shift the apparent stripe on the outer rim."""
    rows = compare_scale(render, theme)
    reports = {mode: values["default"] for mode, values in rows.items()}
    for mode, row in reports.items():
        edge = row["outer_2pt"]
        print(f'{theme} {mode} displacement: mean {row["bend_mae_pt"]}, outer {edge["mae_pt"]}, peak {edge["max_pt"]} pt')
        # The earlier shader measured at most 0.294 pt overall and 2.375
        # at the peak. A second unfiltered color edge pushed peaks past 3.7.
        assert row["bend_mae_pt"] < .31 and edge["mae_pt"] < .8 and row["bend_max_pt"] < 3, row
    return reports
