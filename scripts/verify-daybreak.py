#!/usr/bin/env python3
"""Reconstruct motion, artwork changes and pull distance from Daybreak captures."""
import argparse
import io
import json
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/interaction/daybreak"
STEPS = [line.split(":")[0] for line in (ROOT / "ports/daybreak.steps").read_text().splitlines()]
SUN = {"dawn": (112, 158), "rising": (232, 119), "noon": (352, 80),
       "falling": (472, 119), "dusk": (592, 158)}
BUSY = {"loading", "pending"}


def read(path):
    return json.loads(path.read_text())


def pixels(path, scale, *, mac=False, swift=False):
    with Image.open(path) as source:
        rgb = source.convert("RGB")
        if "icc_profile" in source.info:
            profile = ImageCms.getOpenProfile(io.BytesIO(source.info["icc_profile"]))
            rgb = ImageCms.profileToProfile(rgb, profile, ImageCms.createProfile("sRGB"))
        frame = np.asarray(rgb)[32 * scale if mac else 0:]
        assert frame.shape == ((304 if swift else 484)*scale, 704*scale, 3), (path, frame.shape)
        return frame


def center(image, scale, step):
    crop = image[:304*scale].astype(np.int16)
    y, x = np.where(abs(crop - [255, 251, 225]).max(2) <= 4)
    assert 2250 < len(x) / scale**2 < 2550, (step, len(x))
    return [round((float(q.mean()) + .5) / scale, 2) for q in (x, y)]


def observations(folder, platform):
    if platform == "mac":
        conditions = read(folder / "conditions.json")
        for step in STEPS:
            info = conditions[step + ".png"]
            assert info["applicationActive"] and info["keyWindow"] and info["scale"] == 1
        return [dict(state=name, title=title, windows=int(count), window=wid)
                for name, title, count, wid in
                (line.split("\t") for line in (folder / "windows.tsv").read_text().splitlines())]
    rows = read(folder / "observations.json")
    return rows["states"] if platform == "windows" else rows


def glass_response(clear, frost, scale):
    """Measure the same controls at both endpoints, away from pointer selection."""
    delta = abs(clear.astype(np.int16) - frost).max(axis=2)
    # The artwork directly alongside the badge must stay unchanged.
    backdrop = int(np.count_nonzero(delta[:304*scale, 190*scale:]))
    assert backdrop == 0, backdrop
    labels = (("Dawn", "Noon", "Dusk", "Back", "Play", "Pause", "Step", "Reduce"),
              ("Coast", "Peaks", "Slow", "Cancel", "Missing", "Refresh", "Clear", "Frost"))
    regions = {}
    for row, names in enumerate(labels):
        for col, name in enumerate(names):
            x, y = 44 + 88*col, 334 + 60*row
            area = delta[(y-13)*scale:(y+13)*scale, (x-31)*scale:(x+31)*scale]
            changed = float((area > 3).sum()) / scale**2
            regions[name] = dict(changedAreaPt2=changed, maxChannelDelta=int(area.max()))
            # The accent covers Reduce. Clear and Frost swap selection, so
            # those three cannot independently demonstrate material response.
            if name not in ("Reduce", "Clear", "Frost"):
                assert changed > 62*26/2, (name, changed)
    return dict(backdropChangedPixels=backdrop, controls=regions)


def replay(folder, platform, scale):
    print(platform, scale, flush=True)
    rows = observations(folder, platform)
    assert [r["state"] for r in rows] == STEPS
    assert len({r["window"] for r in rows}) == 1
    frames, sun, bars = {}, {}, {}
    for row in rows:
        step = row["state"]
        assert row["windows"] == 1 and row["title"] == "Daybreak"
        if platform == "windows":
            assert row["dpi"] == 96 and row["size"] == [704, 484]
        if platform in ("x11", "wayland"):
            controls = row["controls"]
            assert not row["assisted"] and len(controls) >= 16
            assert [c["name"] for c in controls if c["focused"]] == ["Dawn"]
            disabled = {c["name"] for c in controls if not c["enabled"]}
            assert disabled == ({"Slow", "Missing", "Refresh"} if step in BUSY else {"Cancel"}), step
        frame = pixels(folder / (step + ".png"), scale, mac=platform == "mac")
        frames[step] = frame
        sun[step] = center(frame, scale, step)
        status = "445770" if STEPS.index(step) < STEPS.index("coast") or step == "cancelled" else "205e5b"
        if step in BUSY:
            status = "695394"
        if step == "broken":
            status = "9f4431"
        rgb = frame[440*scale, 8*scale].astype(int)
        assert abs(rgb - list(bytes.fromhex(status))).max() <= 3, (step, rgb, status)
        if step in ("partial", "armed", "retreat", "ready", "aborted", "pulled"):
            line = frame[4*scale].astype(np.int16)
            expected = {"partial": 352, "armed": 704, "retreat": 242, "ready": 704}.get(step, 0)
            color = [81, 242, 194] if expected == 704 else [255, 255, 255]
            width = round(float((abs(line-color).max(1) <= 3).sum()) / scale, 1)
            assert abs(width-expected) <= 1, (step, width)
            bars[step] = width

    changes = check_frames(frames, sun, scale, True)
    return dict(frames=len(frames), scale=scale, sunCentersPt=sun, pullWidthsPt=bars,
                changedAreaPt2=changes, glassResponse=glass_response(frames["clear"], frames["frost"], scale),
                accessibilityTrees=len(rows) if "controls" in rows[0] else 0)


def check_frames(frames, sun, scale, glass, *, realtime=True):
    # Exclude the badge and title bar when measuring the geometric track.
    stops = {**{s: s for s in SUN}, "center": "noon", "reverse": "noon", "midway": "rising",
             "returned": "dawn", "reduce": "dawn",
             "jump": "dusk", **{s: "noon" for s in STEPS[STEPS.index("manual"):]}}
    if realtime:
        stops.update(settled="dusk", reset="dawn")
    for step, target in stops.items():
        assert np.max(np.abs(np.subtract(sun[step], SUN[target]))) < .8, (step, sun[step])
    if realtime:
        assert sun["paused"] == sun["held"], sun
        for step in ("playing", "paused", "resume"):
            x, y = sun[step]
            assert 111 <= x <= 593 and abs(y - 80 - abs(x-352)*78/240) < 1.5, (step, x, y)

    def delta(first, second, box):
        x, y, right, bottom = (v*scale for v in box)
        def crop(step):
            return frames[step][y:bottom, x:right].astype(np.int16)
        return round(float((abs(crop(first)-crop(second)).max(2) > 12).sum()) / scale**2, 1)

    sky = (0, 10, 704, 304)
    # The Wayland pointer can remain visible at (440, 176) during a held
    # drag. Grade the full-width band below its tip and the progress bar above.
    land = (0, 202, 704, 304)
    pairs = [("reverse", "noon"), ("midway", "rising"), ("returned", "dawn"), ("jump", "dusk")]
    if realtime:
        pairs.extend([("paused", "held"), ("settled", "dusk")])
    for a, b in pairs:
        assert delta(a, b, sky) < 4, (a, b, delta(a, b, sky))
    for a in ("loading", "cancelled", "broken", "pulled", "clear", "frost"):
        assert delta("coast", a, land) < 4, a
    for a in ("pending", "replaced", "late", "press", "partial", "armed", "retreat", "aborted", "again", "ready"):
        assert delta("retry", a, land) < 4, a
    changes = dict(landscape=delta("coast", "retry", land),
                   firstLoad=delta("manual", "coast", land),
                   mesh=delta("dawn", "noon", (180, 2, 700, 47)),
                   label=delta("dawn", "noon", (38, 27, 144, 55)),
                   strength=delta("clear", "frost", (24, 22, 158, 58)))
    assert min(changes["landscape"], changes["firstLoad"]) > 20000, changes
    assert changes["mesh"] > 500 and changes["label"] > 50, changes
    assert changes["strength"] > 100 if glass else changes["strength"] == 0, changes
    return changes


def compare_sky(frame, name, theme, scale, native_dir, *, rounded_window=False):
    ref = pixels(native_dir / f"{theme}-{name}.png", 2, swift=True)
    actual = center(frame, scale, name)
    native = center(ref, 2, name)
    assert max(abs(x - y) for x, y in zip(actual, native)) < 0.8, (actual, native)
    logical = frame[: 304 * scale].reshape(304, scale, 704, scale, 3).mean((1, 3))
    target = ref.reshape(304, 2, 704, 2, 3).mean((1, 3))
    row, col = np.ogrid[:304, :704]
    x, y = SUN[name]
    visible = ((col - x) ** 2 + (row - y) ** 2 > 32**2) & ((col >= 188) | (row >= 86))
    # Windows 11 composites an 8 px rounded window corner over each
    # end of the top edge. Measure the rendered mesh below that cutout.
    if rounded_window:
        visible &= (row >= 8) | ((col >= 8) & (col < 696))
    edge = (row < 4) | (row >= 300) | (col < 4) | (col >= 700)
    i = list(SUN).index(name)
    vertex = logical[
        round(304 * (0.36 + 0.11 * abs(i - 2))), round(704 * (0.34 + 0.08 * i))
    ]
    assert abs(vertex - [255, 218, 140]).max() <= 3, vertex
    delta = abs(target - logical).max(2)
    mean, p95, maximum = (
        delta[visible].mean(),
        np.percentile(delta[visible], 95),
        delta[visible].max(),
    )
    outside = delta[visible & edge].max()
    assert mean < 2.5 and p95 < 9 and maximum <= 15 and outside <= 6, (
        mean,
        p95,
        maximum,
        outside,
    )
    return {
        "center": actual,
        "reference": native,
        "mean": round(float(mean), 3),
        "p95": float(p95),
        "maximum": float(maximum),
        "edge": float(outside),
    }


def web(folder, scale, live):
    frames, sun, native = {}, {}, {}
    for step in STEPS:
        with Image.open(folder / (step+".png")) as image:
            assert image.size == (704*scale, 304*scale), image.size
            frame = frames[step] = np.asarray(image.convert("RGB"))
        sun[step] = center(frame, scale, step)
        if step not in SUN:
            continue
        if reference_dir := os.environ.get("DAYBREAK_SWIFTUI"):
            native[step] = compare_sky(frame, step, "light", scale, Path(reference_dir))
            continue
        reference = pixels(ARCHIVE/"mac/swiftui"/(step+".png"), 1, swift=True)
        expected = center(reference, 1, step)
        assert np.max(np.abs(np.subtract(expected, sun[step]))) < 1
        x, y = SUN[step]
        yy, xx = np.ogrid[:304, :704]
        sky = ((xx-x)**2 + (yy-y)**2 > 32**2) & ((xx > 182) | (yy > 80))
        trial = frame.reshape(304, scale, 704, scale, 3).mean(axis=(1, 3))
        difference = abs(trial - reference).max(2)[sky]
        native[step] = dict(center=expected, mean=round(float(difference.mean()), 2),
                            p95=round(float(np.percentile(difference, 95)), 2))
        assert native[step]["mean"] < 10, (step, native[step])
    changes = check_frames(frames, sun, scale, live)
    return dict(frames=len(frames), scale=scale, sunCentersPt=sun, swiftui=native, changedAreaPt2=changes)



def compare_native(folder):
    """Compare keyframe geometry and color in separate, unobscured regions."""
    reference = folder / "swiftui"
    conditions = read(reference / "conditions.json")
    assert conditions["keyWindow"] and conditions["scale"] == 1
    gpui = read(folder / "conditions.json")
    rows = {}
    for step, target in SUN.items():
        info = gpui[step + ".png"]
        for name in ("os", "appearance", "scale", "reduceMotion", "reduceTransparency", "increaseContrast"):
            assert info[name] == conditions[name], (step, name, info[name], conditions[name])
        native = pixels(reference / (step + ".png"), 1, swift=True)
        trial = pixels(folder / (step + ".png"), 1, mac=True)[:304]
        actual = center(native, 1, step)
        assert np.max(np.abs(np.subtract(actual, target))) < 1, (step, actual)
        y, x = np.ogrid[:304, :704]
        exposed = ((x - target[0])**2 + (y - target[1])**2 > 32**2) & ((x > 182) | (y > 80))
        edge = (x < 4) | (x >= 700) | (y < 4) | (y >= 300)
        difference = np.abs(trial.astype(np.int16) - native).max(2)

        def error(mask):
            samples = difference[mask]
            return dict(mean=round(float(samples.mean()), 2), p95=round(float(np.percentile(samples, 95)), 2))

        rows[step] = dict(nativeCenterPt=actual, glassloomCenterPt=center(trial, 1, step),
                          sky=error(exposed & ~edge), edges=error(edge),
                          badge=error((x >= 33) & (x < 149) & (y >= 21) & (y < 27)))
    return rows


def verify(folder, platform):
    if platform == "linux":
        return {f"{host}/{scale}": replay(folder / host / str(scale), host, scale)
                for host in ("x11", "wayland") for scale in (1, 2)}
    result = replay(folder, platform, 1)
    if platform == "mac" and (folder / "swiftui").is_dir():
        result["swiftui"] = compare_native(folder)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--desktop", type=Path)
    mode.add_argument("--web", nargs=3, metavar=("FOLDER", "SCALE", "BACKEND"))
    mode.add_argument("--linux", type=Path)
    mode.add_argument("--write", action="store_true")
    args = parser.parse_args()
    if args.web:
        path, factor, backend = args.web
        print(json.dumps(web(Path(path), int(factor), backend != "opaque")))
    elif args.desktop:
        verify(args.desktop, "mac" if (args.desktop / "conditions.json").exists() else "windows")
    elif args.linux:
        verify(args.linux, "linux")
    else:
        for name in ("linux", "windows", "mac"):
            folder = ARCHIVE / name
            result = verify(folder, name)
            summary = folder / "results.json"
            if args.write:
                summary.write_text(json.dumps(result, indent=2) + "\n")
            else:
                assert read(summary) == result, name
