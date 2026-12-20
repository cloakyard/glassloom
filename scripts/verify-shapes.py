#!/usr/bin/env python3
"""Compare whole silhouettes and pointer targets. Report glass tint separately."""
import argparse
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms

REFERENCE = Path(__file__).resolve().parents[1]/"evidence/interaction/shapes"
STATES = ("wide", "tall", "border", "restored")
SHAPES = ("rectangle", "rounded", "uneven", "circle", "ellipse", "capsule")
GLASS = ("default", "glass_capsule", "glass_circle")
HITS = ("rectangle rectangle background rounded background rounded uneven background uneven "
        "uneven background circle background background ellipse ellipse background capsule "
        "capsule capsule background").split()


def read(path, scale, metal=False):
    with Image.open(path) as im:
        assert im.width == 520*scale and im.height in ((384*scale, 385*scale) if metal else (352*scale,)), path
        rgb = im.convert("RGB")
        if "icc_profile" in im.info:
            profile = ImageCms.getOpenProfile(io.BytesIO(im.info["icc_profile"]))
            rgb = ImageCms.profileToProfile(rgb, profile, ImageCms.createProfile("sRGB"))
        y = 32*scale if metal else 0
        image = np.asarray(rgb.crop((0, y, 520*scale, y+352*scale)), dtype=np.int16)
    # Compare coverage on the native 2x grid without smoothing away one-pixel defects.
    return image if scale == 2 else image.repeat(2, axis=0).repeat(2, axis=1)


def glass_mask(tile, backdrop_green, theme, state, name):
    contrast = tile[:, :, 1].astype(np.int16, copy=False) - backdrop_green
    middle = int(contrast[96, 152])
    low, high = (12, 32) if theme == "dark" else (54, 90)
    assert low <= middle <= high, (state, name, middle)
    return contrast > middle * .5


def tiles(image, theme, state):
    bg = 41 if theme == "dark" else 240
    assert abs(image[60, 20]-bg).max() <= 2
    assert abs(image[570, 20]-[31, 92, 117]).max() <= 3
    result = {}
    for i, name in enumerate(SHAPES + GLASS):
        x, y = 100+160*(i % 3), (64, 164, 288)[i//3]
        tile = image[2*(y-48):2*(y+48), 2*(x-76):2*(x+76)]
        if name in GLASS:
            mask = glass_mask(tile, image[570, 20, 1], theme, state, name)
        else:
            colors = ([255, 64, 64], [31, 204, 128], [38, 115, 255])
            ink = np.array(colors[(0, 1, 2, 2, 0, 1)[i]])
            mask = np.abs(tile-ink).sum(axis=2) < np.abs(tile-bg).sum(axis=2)
            assert mask[96, 152] == (state != "border"), (state, name, "center")
            # Translucent boundary pixels bias the mean of thin strokes.
            assert abs(np.median(tile[mask], axis=0)-ink).max() <= 3, (state, name, "ink")
        yy, xx = np.where(mask)
        bounds = np.array([xx.min(), yy.min(), xx.max()+1, yy.max()+1])/2
        a, b = (32, 44) if state == "tall" else (64, 32)
        if name in ("circle", "glass_circle"):
            a = b = min(a, b)
        expected = [76-a, 48-b, 76+a, 48+b]
        assert abs(bounds-expected).max() <= .5, (state, name, bounds)
        result[name] = (tile, mask)
    return result


def best_overlap(mask, scale):
    """Maximum binary overlap of any aligned raster on the requested pixel grid."""
    if scale == 2:
        return 1.
    # A 1x pixel covers four 2x samples. For a fixed number of filled
    # pixels, choosing the blocks with most reference ink maximizes IoU.
    height, width = mask.shape
    counts = mask.reshape(height//2, 2, width//2, 2).sum(axis=(1, 3))
    return max(float(counts[counts >= k].sum()/(mask.sum()+(4-counts[counts >= k]).sum()))
               for k in range(1, 5))


def erode(mask):
    """Remove the inner 2 pt using the native 2× grid. Tiles have at least 4 pt of margin."""
    body = mask.copy()
    for dx in range(-4, 5):
        for dy in range(-4, 5):
            if dx*dx + dy*dy <= 16:
                body &= np.roll(mask, (dy, dx), axis=(0, 1))
    return body


def curve_errors(mask, reference, circular, continuous, baseline=None, differences=None):
    # SwiftUI draws an independent white shape mask. The changing glass
    # brightness must not decide which pixels count as the rim.
    results = {}
    for row, y in zip(("panel", "compact", "solid"), (64, 172, 288)):
        for color, x in zip(("gray", "plum", "amber"), (100, 260, 420)):
            region = np.s_[2*y-96:2*y+96, 2*x-148:2*x+148]
            face = mask[region]
            yy, xx = np.where(face)
            assert xx.size, (row, color, "empty reference mask")
            expected = (152, 144) if row == "compact" else (256, 128)
            assert (np.ptp(xx)+1, np.ptp(yy)+1) == expected and face[96, 148], (row, color)
            inside = erode(face)
            outside = erode(~face)
            pair = {}
            for name, image in (("circular", circular), ("continuous", continuous)):
                delta = abs(image[region] - reference[region])
                pair[name] = {
                    key: round(float(delta[area].mean()), 3)
                    for key, area in (("interior", inside), ("rim", face & ~inside),
                                      ("outside", ~face & ~outside))
                }
                assert pair[name]["interior"] <= (2 if row == "solid" else 12), (row, color, pair)
            results[row+"_"+color] = pair
    # Keep regressions visible. Require aggregate improvement separately in
    # each window, never cancellation between appearances or display scales.
    samples = [v for key, v in results.items() if not key.startswith("solid")]
    mean = {mode: round(sum(v[mode]["rim"] for v in samples)/len(samples), 3)
            for mode in ("circular", "continuous")}
    assert mean["continuous"] < mean["circular"], mean
    for row in ("panel_gray", "compact_gray"):
        pair = results[row]
        for band in ("rim", "interior"):
            limit = (baseline["samples"][row]["continuous"][band] + .15
                     if baseline is not None else pair["circular"][band])
            value = pair["continuous"][band]
            if differences is not None and value >= limit:
                differences[f"{row}/{band}"] = dict(measured=value, target_below=round(limit, 3))
            else:
                assert value < limit, (row, band, pair, limit)
    return dict(glass_rim_mean=mean, samples=results)


OFFSETS = (-40, -20, 0, 20, 40, -40)
SHIFTS = [f"{mode}-{i}" for mode in ("shift", "control") for i in range(len(OFFSETS))]


def check_backdrop(image, dx):
    """Register the exposed backdrop independently of the rendered lenses."""
    for col, (a, b) in enumerate([((44,)*3, (178,)*3), ((146, 50, 116), (226, 157, 45)),
                                  ((31, 92, 117), (233, 223, 207))]):
        x = 2*(100+160*col)
        strip = image[24, x-144:x+144]
        split = 144 + 2*dx
        assert abs(strip[:split]-a).max() <= 3 and abs(strip[split:]-b).max() <= 3, (col, dx)
        assert abs(image[480, x] - (48, 153, 229)[col]).max() <= 3, col


def shift_errors(reference, folder, mask, scale, metal):
    # Reuse the independently captured SwiftUI mask. The lower row now contains
    # live glass on three new stationary tones, each counted only once.
    areas = {}
    for row, y in zip(("panel", "compact", "stationary"), (64, 172, 288)):
        for col, x in enumerate((100, 260, 420)):
            tile = np.s_[2*y-96:2*y+96, 2*x-148:2*x+148]
            face = mask[tile]
            body = erode(face)
            areas[(row, col)] = (tile, body, face & ~body)

    def measure(delta, body, rim):
        return {key: round(float(abs(delta[m]).mean()), 3)
                for key, m in (("interior", body), ("rim", rim))}

    result = {}
    for mode, prefix in (("continuous", "shift"), ("circular", "control")):
        stills, changes, stationary = [], [], {}
        for i, dx in enumerate(OFFSETS):
            native = read(reference/f"shift-{i}.png", 2)
            image = read(folder/f"{prefix}-{i}.png", scale, metal)
            check_backdrop(native, dx)
            check_backdrop(image, dx)
            if i == 0:
                first, first_ref = image, native
            else:
                assert np.array_equal(image[476:672], first[476:672]), (folder, prefix, i)
            if i == len(OFFSETS)-1:
                assert np.array_equal(image[8:692], first[8:692]), (folder, prefix, "return")
                drift = abs(native[8:692]-first_ref[8:692])
                assert drift.max() <= 4 and drift.mean() < .01, reference
            for (row, col), (tile, body, rim) in areas.items():
                error = image[tile] - native[tile]
                if row == "stationary":
                    if i == 0:
                        stationary[str((48, 153, 229)[col])] = measure(error, body, rim)
                    continue
                if i < len(OFFSETS)-1:
                    stills.append(measure(error, body, rim))
                if i:
                    actual = image[tile] - prev[tile]
                    expected = native[tile] - prev_ref[tile]
                    # A moving witness strip alone cannot pass with a frozen lens.
                    a, b = (change[body].mean(axis=0) for change in (actual, expected))
                    assert a @ b > 0, ("lens response", folder, prefix, i, row, col, a, b)
                    changes.append(measure(actual - expected, body, rim))
            prev, prev_ref = image, native

        def average(samples):
            return {k: round(sum(s[k] for s in samples)/len(samples), 3) for k in ("interior", "rim")}
        result[mode] = dict(positions=average(stills), changes=average(changes), stationary=stationary)
    return dict(offsets_pt=list(OFFSETS), restored=True, **result)


def compare(reference, candidate, scale, state, differences=None):
    scores = {}
    for name, (native, mask) in reference.items():
        image, actual = candidate[name]
        iou = float(np.count_nonzero(mask & actual)/np.count_nonzero(mask | actual))
        best = best_overlap(mask, scale)
        if name in GLASS:
            minimum = .96
        elif state == "border":
            minimum = best - .01 if scale == 1 else .94
        else:
            minimum = .98 if scale == 1 else .99
        if differences is not None and iou < minimum:
            differences[f"{state}/{name}"] = dict(measured=round(iou, 6), target_at_least=round(minimum, 6))
        else:
            assert iou >= minimum, (state, name, iou)
        row = dict(overlap=round(iou, 6), grid_max=round(best, 6), area_pt2=float(actual.sum()/4),
                   native_area_pt2=float(mask.sum()/4))
        if name in GLASS:
            body = erode(mask)
            delta = abs(native-image)
            row.update(interior_mae=round(float(delta[body].mean()), 3),
                       rim_mae=round(float(delta[mask & ~body].mean()), 3))
        scores[name] = row
    return scores


def check_regular_rim(score, theme, scale):
    """Grade the 128 × 64 pt circular capsule against its own SwiftUI tile."""
    limit = {"light": (9.5, 6.5), "dark": (7.5, 5.75)}[theme][scale-1]
    assert score["rim_mae"] < limit, (theme, scale, "short capsule rim", score, limit)
    assert score["interior_mae"] < (6 if theme == "light" else 4), (theme, scale, score)
    assert score["overlap"] >= (.99 if scale == 1 else .997), (theme, scale, score)


def grade(reference, folder, scale, theme, metal=False):
    # Both renderers can improve independently. Use the recorded default
    # surface on this platform as the optical baseline for the same surface.
    if metal:
        baseline = json.loads((REFERENCE/"results.json").read_text())[theme]
    else:
        baseline = json.loads((REFERENCE/"linux"/theme/"results.json").read_text())[folder.name]
    hits = (folder/"hits.txt").read_text().splitlines()
    return grade_frames(reference, folder, scale, theme, metal, hits, baseline)


def silhouettes(reference, folder, scale, theme, metal, hits, baseline=None, differences=None, *, continuous=True):
    assert hits == (reference/"hits.txt").read_text().splitlines() == HITS, (folder, hits)
    paths = json.loads((reference/"paths.json").read_text())
    assert paths == [{"continuous": True, "circular": False}]*2
    scores = {}
    for name in STATES:
        ref = read(reference/(name+".png"), 2)
        image = read(folder/(name+".png"), scale, metal)
        if name == "wide":
            first, first_ref = image, ref
        if name == "restored":
            assert np.array_equal(image[8:692], first[8:692]), folder
            assert abs(first_ref-ref).max() <= 3
        native = tiles(ref, theme, name)
        trial = tiles(image, theme, name)
        scores[name] = compare(native, trial, scale, name, differences)
        if name in ("wide", "tall"):
            # The neighboring explicit circular capsule has identical size
            # and background. Grade both against the same implicit SwiftUI tile.
            control = compare({"default": native["default"]},
                              {"default": trial["glass_capsule"]}, scale, name)["default"]
            current = scores[name]["default"]
            if continuous:
                assert current["overlap"] > control["overlap"], (folder, name, current, control)
            if baseline is not None:
                limit = baseline["states"][name]["default"]["rim_mae"] + .15
                assert current["rim_mae"] <= limit, (folder, name, current, limit)
            scores[name]["circular_control"] = control
    return scores, paths


def grade_frames(reference, folder, scale, theme, metal, hits, baseline=None, differences=None):
    scores, paths = silhouettes(reference, folder, scale, theme, metal, hits, baseline, differences)
    mask = read(reference/"mask.png", 2)[:, :, 0] > 127
    shifts = shift_errors(reference, folder, mask, scale, metal)
    if baseline is not None:
        for metric in ("positions", "changes"):
            for band in ("rim", "interior"):
                limit = baseline["shifts"]["continuous"][metric][band] + .15
                assert shifts["continuous"][metric][band] <= limit, (folder, metric, band, limit)
    curves = curve_errors(mask, read(reference/"curves.png", 2),
                          read(folder/"circular.png", scale, metal), read(folder/"curves.png", scale, metal),
                          baseline["curves"] if baseline is not None else None, differences)

    def minimum(names, states):
        return min(scores[s][n]["overlap"] for s in states for n in names)
    score = dict(hits=len(hits), restored=True, min_fill_overlap=minimum(SHAPES, ("wide", "tall")),
                 min_border_overlap=minimum(SHAPES, ("border",)), min_glass_overlap=minimum(GLASS, STATES))
    return dict(score=score, states=scores, hits=hits, default_path=paths, curves=curves, shifts=shifts)


def mac(root, theme):
    folder = root/theme
    conditions = json.loads((folder/"swiftui/conditions.json").read_text())
    assert conditions["scale"] == 2 and conditions["keyWindow"]
    assert conditions["appearance"] == ("NSAppearanceNameDarkAqua" if theme == "dark" else "NSAppearanceNameAqua")
    assert not any(conditions[k] for k in ("increaseContrast", "reduceTransparency", "reduceMotion"))
    windows = json.loads((folder/"gpui/conditions.json").read_text())
    for state in (*STATES, "curves", "circular", *SHIFTS):
        window = windows[state+".png"]
        assert window["applicationActive"] and window["mainWindow"]
        assert all(window[k] == v for k, v in conditions.items())
    return dict(os=conditions["os"], **grade(folder/"swiftui", folder/"gpui", 2, theme, True))


def linux(root, theme, reference=REFERENCE):
    mac(reference, theme)
    report = {}
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            folder = root/f"{backend}-{scale}"
            run = grade(reference/theme/"swiftui", folder, scale, theme)
            device = next(line.split("=", 1)[1].strip() for line in (folder/"vulkan.txt").read_text().splitlines()
                          if "deviceName" in line)
            report[folder.name] = dict(adapter=device, **run)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--linux", choices=("light", "dark"))
    mode.add_argument("--web", choices=("light", "dark"))
    mode.add_argument("--opaque", choices=("light", "dark"))
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    if args.web or args.opaque:
        theme = args.web or args.opaque
        hits = (args.root/"hits.txt").read_text().splitlines()
        scores, _ = silhouettes(REFERENCE/theme/"swiftui", args.root, 2, theme, False, hits,
                                continuous=bool(args.web))
        overlap = {s: {name: row["overlap"] for name, row in scores[s].items()} for s in STATES[:-1]}
        print(json.dumps(dict(hits=len(hits), restored=True, overlap=overlap,
                              default_rim_mae={s: scores[s]["default"]["rim_mae"] for s in ("wide", "tall")})))
        raise SystemExit
    report = linux(args.root, args.linux) if args.linux else {t: mac(args.root, t) for t in ("light", "dark")}
    path = args.root/"results.json"
    if args.check_recorded:
        assert report == json.loads(path.read_text()), path
    else:
        path.write_text(json.dumps(report, indent=2)+"\n")
    for label, row in report.items():
        print("Shapes", label, row["score"])
