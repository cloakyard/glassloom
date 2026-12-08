"""Regrade indeterminate progress from timestamped Mac crops or Linux window samples."""
import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image
from fixture import read_rgb

LEVELS = dict(known=25, waiting=25, reduced=25, still=25, resume=25, half=50,
              restart=50, finished=100, idle=100)
MOVING = ("waiting", "resume", "restart")
STILL = ("reduced", "still")


def check_nodes(nodes, phase, source):
    assert set(nodes) == {"Download", "Sync", "Capacity", "Reserve"}
    for name, node in nodes.items():
        gauge = name in ("Capacity", "Reserve")
        busy = not gauge and phase in MOVING + STILL
        value = LEVELS[phase] / 100
        if source == "linux":
            assert node["role"] == ("level bar" if gauge else "progress bar")
            assert node["busy"] is busy and ("Value" in node["interfaces"]) != busy, node
            assert node["value"] == (None if busy else value), node
        else:
            role = "AXBusyIndicator" if busy else "AXProgressIndicator"
            if gauge:
                role = "AXLevelIndicator" if source == "gpui" else "AXUnknown"
            assert node["role"] == role and node["actions"] == [] and node["writable"] is False, node
            expected = (None, None, 0) if busy else (0, 1, value)
            assert (node["min"], node["max"], node["value"]) == expected, node


def picture(folder, name, phase, scale):
    frame = read_rgb(folder, name)
    assert frame.shape == ((341 if folder.name == "gpui" else 340)*scale, 360*scale, 3)
    bar = frame[66*scale:74*scale, 60*scale:300*scale]
    wheel = frame[114*scale:146*scale, 164*scale:196*scale]
    row = bar[4*scale]
    width = np.count_nonzero(row[:, 0]-row[:, 2] > 32)/scale
    if phase in STILL:
        assert 100 < width < 190 and np.ptp(wheel[:, :, 0]) > 20
    elif phase not in MOVING:
        assert abs(width-2.4*LEVELS[phase]) <= 2, (name, width)
    return bar, wheel


def changes(pictures):
    return [int(np.ptp(group, axis=0).max()) for group in zip(*pictures)]


def linux_run(folder, theme, scale):
    data = json.loads((folder/"input.json").read_text())
    assert folder.name == f'{data["backend"]}-{scale}' and data["scale"] == scale
    assert data["clientsAgree"] is True
    assert set(data["phases"]) == LEVELS.keys() - {"idle", "still"}
    results = {}
    for phase, nodes in data["phases"].items():
        check_nodes(nodes, phase, "linux")
        diff = changes([picture(folder, f"{phase}-{i}", phase, scale) for i in range(3)])
        assert min(diff) > 20 if phase in MOVING else max(diff) == 0, (folder, phase, diff)
        results[phase] = diff
    adapter = next(line.split("=", 1)[1].strip() for line in (folder/"vulkan.txt").read_text().splitlines()
                   if line.strip().startswith("deviceName"))
    return dict(appearance=theme, adapter=adapter, clientsAgree=True, maxBarAndWheelChange=results)


def crops(folder, count):
    archive = folder/"motion.npz"
    raw = folder/"frames.bgra"
    if raw.exists():
        frames = np.memmap(raw, dtype="u1", mode="r").reshape(count, 180, 480, 4)[:, :, :, 2::-1]
        np.savez_compressed(archive, bar=frames[:, 12:28], wheel=frames[:, 108:172, 208:272])
    with np.load(archive, allow_pickle=False) as saved:
        bar, wheel = saved["bar"], saved["wheel"]
    assert bar.shape == (count, 16, 480, 3) and wheel.shape == (count, 64, 64, 3)
    return bar, wheel


def period(times, values, low, high):
    # Use presentation time, rather than assuming a fixed refresh rate.
    grid = np.arange(times[0], times[-1], 5)
    samples = np.stack([np.interp(grid, times, channel) for channel in values.T], axis=1)
    return min(range(low//5, high//5+1), key=lambda n: abs(samples[n:]-samples[:-n]).mean())*5


def motion(times, line, spokes, dark):
    assert len(times) >= 60 and times[-1]-times[0] >= 3250 and np.diff(times).max() < 160
    # Both ends must light up and dim. Unwrap the brightest (dark mode)
    # or darkest spoke to reject a stationary or counterclockwise spinner.
    assert np.ptp(line[:, [1, -2]], axis=0).min() > 100
    assert np.ptp(spokes, axis=0).min() > 20
    angles = np.unwrap(np.argmax(spokes if dark else -spokes, axis=1)*np.pi/4)
    turns = (angles[-1]-angles[0])/(2*np.pi)
    assert abs(turns-(times[-1]-times[0])/800) < .3, turns
    sweep = period(times, line, 1600, 2200)
    spin = period(times, spokes, 640, 960)
    assert abs(sweep-1900) <= 40 and abs(spin-800) <= 20, (sweep, spin)
    return dict(barMs=sweep, spinnerMs=spin, clockwiseTurns=round(float(turns), 3))


def mac_run(folder, theme):
    source = folder.name
    data = json.loads((folder/"input.json").read_text())
    assert data["scale"] == 2 and not any(data[k] for k in ("reduceMotion", "reduceTransparency", "increaseContrast"))
    times = np.array(data["frames"])
    assert np.isfinite(times).all() and (np.diff(times) > 0).all()
    bar, wheel = crops(folder, len(times))
    line = bar[:, 8, ::6, 0].astype(float)
    angles = np.arange(8)*np.pi/4
    spokes = wheel[:, np.rint(32-22*np.cos(angles)).astype(int),
                   np.rint(32+22*np.sin(angles)).astype(int), 0].astype(float)
    expected = [p for p in LEVELS if source == "gpui" or p not in (*STILL, "resume")]
    assert [e["name"] for e in data["events"]] == expected
    pictures, report = {}, {"os": data["os"]}
    last = -1
    for event in data["events"]:
        phase = event["name"]
        assert last < event["ms"] < event["end"]
        last = event["end"]
        state = -1 if phase in MOVING else -2 if phase in STILL else LEVELS[phase]
        assert event["state"] == state
        check_nodes(json.loads((folder/f"{phase}.json").read_text()), phase, source)
        pictures[phase] = picture(folder, phase, phase, 2)
        mask = (times >= event["ms"]+150) & (times <= event["end"])
        if phase == "waiting":
            start = event["ms"]
            report["waitingFrames"] = int(mask.sum())
            if source != "optional":
                report.update(motion(times[mask], line[mask], spokes[mask], theme == "dark"))
            late = mask & (times > start + 500)
            report["lateFrames"] = int(late.sum())
        if phase in MOVING and source != "optional":
            assert mask.sum() >= 10 and np.ptp(line[mask], axis=0).max() > 100
            assert np.ptp(spokes[mask], axis=0).max() > 20
        if source == "gpui" and phase not in MOVING and mask.any():
            assert np.ptp(bar[mask], axis=0).max() == np.ptp(wheel[mask], axis=0).max() == 0
    if source == "gpui":
        assert changes([pictures[p] for p in STILL]) == [0, 0]
        assert changes([pictures["finished"], pictures["idle"]]) == [0, 0]
    return report, (times-start, bar, wheel)


def difference(native, actual):
    # Same elapsed times for both sources. Do not optimize the offset per clip.
    grid = np.arange(150, 3500, 1000/60)
    def sample(track):
        times, bar, wheel = track
        idx = np.searchsorted(times, grid, side="right")-1
        assert idx.min() >= 0 and np.max(grid-times[idx]) < 160
        return bar[idx].astype(int), wheel[idx].astype(int)
    bar, wheel = [round(float(np.abs(a-b).mean()), 3) for a, b in zip(sample(native), sample(actual))]
    return dict(bar=bar, spinner=wheel)


def movie(root, theme, tracks):
    # Match by elapsed time from the command. Hold each sample until its successor.
    frames = []
    for t in np.arange(0, 3500, 1000/30):
        image = np.empty((256, 512, 3), dtype="u1")
        for y, (times, bar, wheel) in zip((0, 128), tracks):
            i = np.searchsorted(times, t, side="right")-1
            assert 0 <= i < len(times)
            image[y:y+128] = wheel[i, 0, 0]
            image[y+16:y+32, 16:496] = bar[i]
            image[y+48:y+112, 224:288] = wheel[i]
        frames.append(image)
    Image.fromarray(frames[10]).save(root/f"{theme}.png")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                    "-s", "512x256", "-r", "30", "-i", "-", "-an", "-vcodec", "libx264",
                    "-crf", "15", "-pix_fmt", "yuv420p", "-movflags", "+faststart", root/f"{theme}.mp4"],
                   input=np.stack(frames).tobytes(), check=True)


def verify(root, linux=None, video=False):
    if linux:
        return {f"{backend}-{s}": linux_run(root/f"{backend}-{s}", linux, s)
                for backend in ("x11", "wayland") for s in (1, 2)}
    report = {}
    for theme in ("light", "dark"):
        runs = {source: mac_run(root/theme/source, theme) for source in ("swiftui", "gpui", "optional")}
        report[theme] = {key: value[0] for key, value in runs.items()}
        assert len({row["os"] for row in report[theme].values()}) == 1
        for key in ("barMs", "spinnerMs"):
            assert abs(report[theme]["gpui"][key]-report[theme]["swiftui"][key]) <= 20
        reference = runs["swiftui"][1]
        score = difference(reference, runs["gpui"][1])
        assert score["bar"] < 10 and score["spinner"] < 3, score
        report[theme]["rgbMAE"] = score
        before = root/theme/"before"
        if before.is_dir():
            data = json.loads((before/"input.json").read_text())
            start = next(e["ms"] for e in data["events"] if e["name"] == "waiting")
            times = np.array(data["frames"])-start
            report[theme]["beforeRgbMAE"] = difference(reference, (times, *crops(before, len(times))))
        if video:
            movie(root, theme, [runs[k][1] for k in ("swiftui", "gpui")])
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--linux", choices=("light", "dark"))
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--video", action="store_true")
    args = parser.parse_args()
    result = verify(args.root, args.linux, args.video)
    path = args.root/"results.json"
    if args.check_recorded:
        assert json.loads(path.read_text()) == result, path
    else:
        path.write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")
    print("Waiting, restart and accessibility checks passed", args.linux or "macOS", args.root)
