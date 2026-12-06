#!/usr/bin/env python3
"""Check settled scroll positions, button colors and side outlines on textured backgrounds."""
import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from button_frames import STOPS, read

SCENES = ("coffee", "rocket", "lines")
STATES = ("enabled", "disabled")
OFFSETS = (0, 17, 43, 17, 0)
NAMES = [f"{scene}-{state}-{i}" for scene in SCENES for state in STATES for i in range(5)]
# Intrinsic widths in points from the native size study, in tab order.
WIDTHS = (41.5, 62.5, 50.5, 75.5, 59.5, 88, 63.5, 92, 71.5, 100)
HEIGHTS = (13, 20, 24, 28, 36)


def pack(path, scale):
    # Preserve every compared pixel and an exposed strip between rows, including
    # the reverse trip. Index identical crops together only after capture.
    index, unique = [], {}
    for name in NAMES:
        with Image.open(path/(name+".png")) as im:
            assert im.width == 360*scale and im.height in (340*scale, 341*scale)
            frame = np.asarray(im.convert("RGB"))
        panel = np.zeros((222*scale, 300*scale, 3), np.uint8)
        panel[:2*scale] = frame[135*scale:137*scale, 30*scale:330*scale]
        for i in range(10):
            x, y = (90+180*(i % 2))*scale, (46+62*(i//2))*scale
            u, v = (i % 2)*112*scale, (2+44*(i//2))*scale
            panel[v:v+44*scale, u:u+112*scale] = frame[y-22*scale:y+22*scale, x-56*scale:x+56*scale]
        key = panel.tobytes()
        if key not in unique:
            unique[key] = len(unique)
            Image.fromarray(panel).save(path/f"crop-{unique[key]}.png")
        index.append(unique[key])
    (path/"crops.json").write_text(json.dumps(index)+"\n")


def load(path, theme, linux=False):
    data = read(path)
    s = data["scale"]
    if linux:
        assert path.name == f"{data['backend']}-{s}"
    else:
        assert s == 2 and data["dark"] == (theme == "dark")
        assert not any(data[k] for k in ("keyboardNavigation", "increaseContrast",
                                         "reduceMotion", "reduceTransparency"))
    assert [p["name"] for p in data["phases"]] == NAMES
    if (path/(NAMES[0]+".png")).exists():
        pack(path, s)
    ids = json.loads((path/"crops.json").read_text())
    strips, crops = [], []
    for phase, index in zip(data["phases"], ids, strict=True):
        assert phase["actions"] == 0
        if linux:
            assert phase["focused"] == []
            assert phase["clickable"] == (list(range(10)) if "-enabled-" in phase["name"] else [])
        else:
            assert phase["focus"] == -1
        with Image.open(path/f"crop-{index}.png") as im:
            assert im.size == (300*s, 222*s)
            panel = np.array(im.convert("RGB"), dtype=np.int16)
        strips.append(panel[:2*s])
        tiles = panel[2*s:, :224*s].reshape(5, 44*s, 2, 112*s, 3)
        crops.append(tiles.transpose(0, 2, 1, 3, 4).reshape(10, 44*s, 112*s, 3))
    strips = np.stack(strips).reshape(3, 2, 5, 2*s, 300*s, 3)
    crops = np.stack(crops).reshape(3, 2, 5, 10, 44*s, 112*s, 3)
    for scene, band, tiles in zip(SCENES, strips, crops):
        # Compare every position to the same exposed patch of the first frame.
        base = band[0, 0]
        if scene == "lines":
            assert np.all(base[:, 33*s:34*s] < 5) and np.all(base[:, 12*s:16*s] > 250)
        else:
            source = Path(__file__).resolve().parents[1]/"reference"/"groups"/(scene+".png")
            with Image.open(source) as photo:
                expected = photo.crop((110, 165, 410, 167)).resize((300*s, 2*s), Image.Resampling.BILINEAR)
                # The Mac display profile differs from the source PNG's sRGB.
                assert mean(abs(base-np.asarray(expected))) < 14, (path, scene, "wrong photo")
        for i, offset in enumerate(OFFSETS):
            ref = base[:, 48*s:288*s]
            got = band[:, i, :, (48-offset)*s:(288-offset)*s]
            assert np.max(abs(got-ref)) <= 1, (path, scene, i, "wrong position")
            if offset:
                assert np.mean(abs(band[0, i]-base)) > 1, (path, scene, i, "stationary")
        assert np.max(abs(tiles[:, :2]-tiles[:, 4:2:-1])) <= 2, (path, scene, "return")
        change = tiles[0]-tiles[1]
        sign = 1 if theme == "dark" else -1
        assert np.min((sign*change).max(axis=(2, 3, 4))) > 15, (path, scene, "label")
        assert np.max(abs(change[:, :, :, :4*s])) <= 2, (path, scene, "background")
    return strips, crops


def samples(pair, flat=None):
    # Archived replays lack a flat reference. Preserve their original method
    # separately so the effect of changing the measurement remains visible.
    a, b = pair[:, :3]
    delta = abs(a-b).mean((0, 4))
    y, x = np.indices(delta.shape[1:])
    x, y = abs((x+.5)/2-56), abs((y+.5)/2-22)
    center = (x < 12) & (y < 4)
    rows = []
    for i, width in enumerate(WIDTHS):
        h = HEIGHTS[i//2]
        inset = width/2-x
        legacy = np.argsort(-delta[i, center])[:30]
        strokes = legacy
        if flat is not None:
            cx, cy = 2*(90+180*(i % 2)), 2*(46+62*(i//2))
            enabled, disabled = flat[:, cy-8:cy+8, cx-24:cx+24].reshape(2, -1, 3)
            unchanged = (enabled == disabled).all(1)
            assert unchanged.any()
            face_color = np.median(enabled[unchanged], axis=0)
            contrast = abs(disabled-face_color).mean(1)
            strokes = np.argsort(-contrast)[:30]
            assert contrast[strokes].min() > 30 and abs(enabled-disabled).mean(1)[strokes].min() > 5
        sides = (abs(inset) < 1.05) & (y <= h/6)
        inside = (inset >= 1.05) & (inset < 6.1) & (y <= h/6)
        face = (inset > 5) & (y < h/2-2)
        rows.append(dict(ink=b[:, i, center][:, strokes].mean(1), side=b[:, i, sides],
                         inside=b[:, i, inside], face=b[:, i, face], blank=delta[i, face] < 1))
        if flat is not None:
            rows[-1]["legacy_ink"] = b[:, i, center][:, legacy].mean(1)
    return rows


def mean(values):
    return round(float(np.mean(values)), 3)


def score(native, actual):
    rows = {}
    for label, a, b in zip(STOPS, native, actual, strict=True):
        row = {}
        for key in ("ink", "side", "inside", "face"):
            diff = a[key]-b[key]
            if key == "face":
                diff = diff[:, a["blank"] & b["blank"]]
            row[key] = mean(abs(diff))
            if key == "side":
                row["side_change"] = mean(abs(np.diff(diff, axis=0)))
        if "legacy_ink" in a:
            row["legacy_ink"] = mean(abs(a["legacy_ink"]-b["legacy_ink"]))
        rows[label] = row
    return dict(mae={k: mean([r[k] for r in rows.values()]) for k in rows[STOPS[0]]}, rows=rows)


def linux(root, theme):
    results = {}
    for scale in (1, 2):
        x = load(root/f"x11-{scale}", theme, True)
        w = load(root/f"wayland-{scale}", theme, True)
        assert all(np.array_equal(a, b) for a, b in zip(x, w)), (theme, scale, "compositor mismatch")
        results[str(scale)] = dict(matched_frames=len(NAMES), matched_buttons=len(NAMES)*10)
    return dict(appearance=theme, offsets_pt=OFFSETS, scales=results)


def board(path, frames, video):
    # The movie holds captured stills for one second each. Never interpolate.
    font = ImageFont.load_default(size=24)
    pages = []
    for step, offset in enumerate(OFFSETS):
        page = Image.new("RGB", (800, 604), "#faf9f6")
        pen = ImageDraw.Draw(page)
        for j, (app, (_, crops)) in enumerate(frames.items()):
            x = (2*j+1)*400//len(frames)
            title = dict(swiftui="SwiftUI", previous="GPUI before", gpui="GPUI now")[app]
            pen.text((x, 24), title, font=font, fill="#202321", anchor="mm")
            for row, i in enumerate((2, 0, 1)):
                scene = ("Coffee", "Launch · held out", "Fine lines")[i]
                y = 48+138*row
                if not j:
                    pen.text((400, y+22), scene, font=font, fill="#202321", anchor="mm")
                tile = crops[i, 1, step, 9]
                page.paste(Image.fromarray(tile.astype("uint8")), (x-112, y+44))
        # Leave space below the last crop for native playback controls on narrow screens.
        caption = "Starting position" if step == 0 else ("Back at the start" if step == 4 else f"{offset} pt left of start")
        pen.text((400, 486), caption, font=font, fill="#444842", anchor="mm")
        pen.line((142, 523, 658, 523), fill="#c1c3c2", width=2)
        for stop in set(OFFSETS):
            x = 658-stop*12
            pen.ellipse((x-6, 517, x+6, 529), fill="#202321" if offset == stop else "#c1c3c2")
        pages.append(page)
    pages[0].save(path.with_suffix(".png"))
    if video:
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                        "-s", "800x604", "-framerate", "1", "-i", "-", "-r", "24", "-c:v", "libx264",
                        "-crf", "12", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path.with_suffix(".mp4"))],
                       input=b"".join(page.tobytes() for page in pages), check=True)


def mac(root, theme, video=False):
    apps = ["swiftui", "gpui"]
    if (root/theme/"previous"/"focus.json").exists():
        apps.insert(1, "previous")
    os = read(root/theme/"swiftui")["os"]
    assert all(read(root/theme/app)["os"] == os for app in apps)
    frames = {app: load(root/theme/app, theme) for app in apps}
    flat = dict.fromkeys(apps)
    if any((root/theme/app/"disabled.png").exists() for app in apps):
        for app in apps:
            flat[app] = np.stack([np.asarray(Image.open(root/theme/app/(s+".png")).convert("RGB"),
                                             dtype=np.int16) for s in STATES])
    scores = {}
    for j, scene in enumerate(SCENES):
        native = samples(frames["swiftui"][1][j], flat["swiftui"])
        scores[scene] = {}
        for app in apps[1:]:
            strip, crops = frames[app]
            error = mean(abs(strip[j]-frames["swiftui"][0][j]))
            assert error < 1, (theme, scene, app, error)
            scores[scene][app] = dict(strip_error=error, **score(native, samples(crops[j], flat[app])))
        current = scores[scene]["gpui"]["mae"]
        assert current["side"] < 10 and current["side_change"] < 11, (theme, scene, current)
        assert current["ink"] < (19 if theme == "light" else 8), (theme, scene, current)
        assert current["face"] < 9 and current["inside"] < 10, (theme, scene, current)
        if "previous" in apps:
            old = scores[scene]["previous"]["mae"]
            assert all(current[k] < old[k] for k in current), (theme, scene, current, old)
    board(root/theme, frames, video)
    return dict(os=os, offsets_pt=OFFSETS, scenes=scores)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--linux", choices=("light", "dark"))
    parser.add_argument("--video", action="store_true")
    args = parser.parse_args()
    result = linux(args.root, args.linux) if args.linux else {t: mac(args.root, t, args.video) for t in ("light", "dark")}
    (args.root/"results.json").write_text(json.dumps(result, indent=2)+"\n")
    print("Button detail checks passed", args.root)
