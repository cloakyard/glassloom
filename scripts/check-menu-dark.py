"""Regrade the dark iOS/iPadOS 27.3 Layers button and menu silhouettes."""
import argparse
import json
from pathlib import Path
import re
import subprocess

import numpy as np
from PIL import Image


ROOT = Path(__file__).resolve().parents[1] / "evidence/interaction/convergence/menu/dark"
# Pixels per point, red touch marker y in points, crop x and y in pixels.
DEVICES = {"iPhone": (3, 666, 202, 570), "iPad": (2, 819, 594, 692)}
GESTURES = (5, 7, 8, 17, 18)
# Store three nested luma thresholds as a four-level image to keep shadow sensitivity testable.
LEVELS = (62, 63, 64)
COLUMNS = 4


def markers(movie, model, starts):
    """Keep marker transitions on the film clock, including the first blue frame."""
    scale, y, _, _ = DEVICES[model]
    result = {}
    for gesture, start in zip(("17", "18"), starts):
        decoded = subprocess.run([
            "ffmpeg", "-hide_banner", "-loglevel", "info", "-fflags", "+igndts", "-copyts",
            "-ss", str(start), "-i", str(movie), "-vf",
            f"crop=8:8:{20*scale-4}:{y*scale-4},showinfo,setpts=N/TB",
            "-frames:v", "64", "-fps_mode", "passthrough", "-pix_fmt", "rgb24",
            "-f", "rawvideo", "-"
        ], capture_output=True, check=True)
        times = re.findall(r" pts:\s*\d+ pts_time:([\d.]+)", decoded.stderr.decode())
        frames = np.frombuffer(decoded.stdout, np.uint8).reshape(-1, 8, 8, 3)
        transitions = []
        for stamp, frame in zip(times, frames):
            rgb = frame[2:6, 2:6].mean(axis=(0, 1))
            if rgb.argmax() == len(transitions) and rgb.max() > 200:
                transitions.append([round(float(stamp)*1000), *rgb.round().astype(int).tolist()])
                if len(transitions) == 3:
                    break
        result[gesture] = transitions
    return result


def capture(movie, output, model):
    scale, marker_y, x, y = DEVICES[model]
    size = 310 * scale
    # Feed the same frame to the marker and crop branches, preserving film time through showinfo.
    # The dark recordings have 18 contacts each, including seven swipes and intervening taps.
    filters = (f"split[a][b];[a]crop={size}:{size}:{x}:{y}[button];"
               f"[b]crop=8:8:{20*scale-4}:{marker_y*scale-4},pad={size}:8:0:0[marker];"
               "[button][marker]vstack,showinfo,setpts=N/TB")
    # Seek near the retained contacts to bound the raw frame allocation. The red marker sets zero.
    starts = ([24.9, 34.45, 40.3, 70.7, 74.9] if model == "iPhone"
              else [39.35, 49.5, 55.74, 88.4, 92.58])
    paths = {}
    for gesture, start in zip(GESTURES, starts):
        end = 320 if gesture < 17 else 800
        result = subprocess.run([
            "ffmpeg", "-hide_banner", "-loglevel", "info", "-fflags", "+igndts", "-copyts",
            "-ss", str(start), "-i", str(movie), "-vf", filters, "-frames:v",
            "44" if gesture < 17 else "100", "-fps_mode", "passthrough",
            "-pix_fmt", "rgb24", "-f", "rawvideo", "-"
        ], capture_output=True, check=True)
        times = re.findall(r" pts:\s*\d+ pts_time:([\d.]+)", result.stderr.decode())
        frames = np.frombuffer(result.stdout, np.uint8).reshape(-1, size+8, size, 3)
        if len(times) < len(frames):
            raise ValueError("Missing presentation timestamps")
        strips = []
        stamps = []
        down = None
        for stamp, frame in zip(times, frames):
            ms = round(float(stamp)*1000)
            if down is None:
                r, g, b = frame[size+2:size+6, 2:6].mean(axis=(0, 1))
                if r < 135 or max(g, b) > 135:
                    continue
                down = ms
            elapsed = ms - down
            if stamps and elapsed == stamps[-1]:
                continue
            # A single green cutoff loses part of the dim returning shoulder on blue stripes.
            r, g, b = frame[:size].astype(np.int16).transpose(2, 0, 1)
            luma = 21*r + 72*g + 7*b
            # Retain the exact masks at all three levels.
            strips.append(sum((luma >= 100*level).astype(np.uint8)*85 for level in LEVELS))
            stamps.append(elapsed)
            if elapsed >= end:
                break
        if down is None or stamps[-1] < end:
            raise ValueError(f"Incomplete gesture {model} {gesture}")
        # Keep the large phone atlas below 24k px tall. The last row can contain empty slots.
        height = (len(strips)+COLUMNS-1) // COLUMNS
        atlas = np.zeros((size*height, size*COLUMNS), np.uint8)
        for i, strip in enumerate(strips):
            row, col = divmod(i, COLUMNS)
            atlas[row*size:(row+1)*size, col*size:(col+1)*size] = strip
        Image.fromarray(atlas).save(output / f"{model}-{gesture}.png")
        paths[str(gesture)] = {"downMs": down, "timesMs": stamps}
    return paths


def contours(root, model, gesture, frames):
    times = frames["timesMs"]
    if not times or times[0] != 0 or any(b <= a for a, b in zip(times, times[1:])):
        raise ValueError("Missing press or nonmonotonic presentation time")
    if times[-1] < (320 if gesture < 17 else 800):
        raise ValueError("Incomplete recording")
    scale = DEVICES[model][0]
    size = 310 * scale
    with Image.open(root / f"{model}-{gesture}.png") as image:
        height = (len(times)+COLUMNS-1) // COLUMNS
        if image.mode != "L" or image.size != (COLUMNS*size, height*size):
            raise ValueError("Unexpected mask dimensions")
        atlas = np.asarray(image)
        if len(times) % COLUMNS and np.any(atlas[-size:, (len(times) % COLUMNS)*size:]):
            raise ValueError("Mask without presentation time")
    rows, sensitivity = [], []
    for index, t in enumerate(times):
        row, col = divmod(index, COLUMNS)
        crop = atlas[row*size:(row+1)*size, col*size:(col+1)*size]
        values = []
        for level in (85, 170, 255):
            mask = crop >= level
            axes = [np.flatnonzero(mask.sum(axis=i) > 6*scale) for i in (0, 1)]
            if any(not len(axis) or axis[0] == 0 or axis[-1] == size-1 for axis in axes):
                raise ValueError(f"Missing or cropped contour in {model} {gesture} at {t}")
            values.append([round(float(a[-1]-a[0]+1)/scale, 2) for a in axes])
        rows.append([t, *values[1]])
        sensitivity.append(np.ptp(values, axis=0))
    spans = np.array(sensitivity)
    if spans.max() > 1.5 or np.count_nonzero(spans > .5) > 1:
        raise ValueError(f"Unstable contour in {model} {gesture}")
    return rows, spans


def measure(root):
    films = json.loads((root / "frames.json").read_text())
    clocks = json.loads((root / "markers.json").read_text())
    results = {}
    for model in DEVICES:
        lifts, returns = {}, {}
        for gesture in GESTURES:
            frames = films[model][str(gesture)]
            rows, span = contours(root, model, gesture, frames)
            if gesture != 17:
                narrow = next(i for i, row in enumerate(rows) if i and
                              row[1] < max(r[1] for r in rows[:i])-2)
                trough = min((r for r in rows[narrow:] if r[0] <= 300), key=lambda r: r[1])
                if not any(w > trough[1]+2 for t, w, h in rows if trough[0] < t <= 320):
                    raise ValueError(f"Missing re-expansion in {model} {gesture}")
                samples = [r for r in rows[:narrow] if r[0] <= 200]
                lifts[str(gesture)] = dict(samples=samples, narrowingMs=rows[narrow][0], trough=trough)
                print(model, gesture, "lift", len(samples), "narrow", rows[narrow][0],
                      "minimum", trough, "threshold span", span[:rows.index(trough)+1].max(0))
            if gesture in (17, 18):
                for theme in ("dark", "light"):
                    marks = clocks[theme][model][str(gesture)]
                    if (len(marks) != 3 or not marks[0][0] < marks[1][0] < marks[2][0]
                            or any(m[i+1] < 200 for i, m in enumerate(marks))):
                        raise ValueError("Missing touch marker transition")
                    if theme == "dark" and any(m[0]-frames["downMs"] not in frames["timesMs"] for m in marks):
                        raise ValueError("Dark marker outside movie frames")
                if gesture == 17:
                    # Last wide frame before the settled menu loses more than two points.
                    first = next(i for i, row in enumerate(rows) if rows[0][1]-row[1] > 2)
                    peak = rows[first-1][0]
                else:
                    peak = max(rows, key=lambda r: r[1])[0]
                if rows[-1][0] < peak+320:
                    raise ValueError("Return cut short")
                samples = []
                for t, w, h in rows:
                    if peak <= t <= peak+320 and (not samples or samples[-1][1:] != [w, h]):
                        samples.append([t-peak, w, h])
                returns[str(gesture)] = dict(peakMs=frames["downMs"]+peak, samples=samples)
                print(model, gesture, "return", len(samples), "peak", peak,
                      "minimum", min(samples, key=lambda r:r[1]),
                      "threshold span", span[[peak <= r[0] <= peak+320 for r in rows]].max(0))
        results[model] = {"lift": lifts, "return": returns}
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, nargs=4,
                        metavar=("PHONE_DARK", "TABLET_DARK", "PHONE_LIGHT", "TABLET_LIGHT"))
    parser.add_argument("--output", type=Path, help="fresh directory for a new capture")
    args = parser.parse_args()
    if bool(args.capture) != bool(args.output):
        parser.error("Use --capture with --output")
    folder = args.output or ROOT
    if args.capture:
        folder.mkdir(parents=True)
        data = {model: capture(movie, folder, model) for model, movie in zip(DEVICES, args.capture)}
        (folder / "frames.json").write_text(json.dumps(data)+"\n")
        movies = args.capture
        clocks = {"dark": {"iPhone": markers(movies[0], "iPhone", (70.7, 74.9)),
                           "iPad": markers(movies[1], "iPad", (88.4, 92.58))},
                  "light": {"iPhone": markers(movies[2], "iPhone", (81.85, 86.0)),
                            "iPad": markers(movies[3], "iPad", (70.8, 75.15))}}
        (folder / "markers.json").write_text(json.dumps(clocks)+"\n")
    report = measure(folder)
    target = folder / "samples.json"
    if args.capture:
        target.write_text(json.dumps(report)+"\n")
    elif json.loads(target.read_text()) != report:
        raise ValueError("Saved samples differ from measured dark outlines")
