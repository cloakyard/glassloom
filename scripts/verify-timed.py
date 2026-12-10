"""Measure timer travel, count direction, accessibility, and replacement by a fixed value."""
import argparse
import json
from pathlib import Path

import numpy as np
from fixture import read_rgb
from indicator_motion import crops, movie, period

PHASES = dict(known=25, up=-3, full=-3, down=-4, empty=-4, restart=-3, interrupt=50, idle=50)
ENDS = dict(known=.25, full=1., empty=0., interrupt=.5, idle=.5)


def width(row, scale):
    # Both the active amber and the inactive neutral face exceed the teal track's red.
    mask = row[..., 0] > 120
    length = mask.sum(axis=-1) / scale
    # A trailing or disjoint segment cannot stand in for a leading fill.
    assert np.all(mask[..., 2*scale]) and np.all(np.diff(mask[..., 2*scale:].astype(int), axis=-1) <= 0)
    return length


def nodes(row, phase, source, pixels):
    assert set(row) == {"Download", "Sync", "Capacity", "Reserve"}
    timed = phase not in ("known", "interrupt", "idle")
    for name, node in row.items():
        gauge = name in ("Capacity", "Reserve")
        busy = name == "Sync" and timed
        if source == "linux":
            assert node["role"] == ("level bar" if gauge else "progress bar")
            assert node["busy"] is busy
            if busy:
                assert node["value"] is None
                continue
        else:
            assert node["actions"] == [] and node["writable"] is False
            if timed and not gauge and source == "swiftui":
                assert node["role"] == "AXUnknown" and all(node[k] is None for k in ("value", "min", "max"))
                continue
            if busy:
                assert node["role"] == "AXBusyIndicator" and node["value"] == 0
                assert node["min"] is node["max"] is None
                continue
            role = ("AXUnknown" if source == "swiftui" else "AXLevelIndicator") if gauge else "AXProgressIndicator"
            assert node["role"] == role and (node["min"], node["max"]) == (0, 1), node
        if gauge:
            assert node["value"] == (.5 if phase in ("interrupt", "idle") else .25)
        elif phase in ENDS:
            assert node["value"] == ENDS[phase]
        else:
            # The external read follows the screenshot while the bar is moving.
            assert 0 <= node["value"] <= 1 and abs(node["value"]*240-pixels) < 36, (phase, node, pixels)


def still(folder, name, scale, phase, row, source):
    image = read_rgb(folder, name)
    assert image.shape == ((341 if source == "gpui" else 340)*scale, 360*scale, 3)
    length = float(width(image[70*scale, 60*scale:300*scale], scale))
    if phase in ENDS:
        assert abs(length-max(4, ENDS[phase]*240-1)) <= 2, (folder, phase, length)
    nodes(row, phase, source, length)
    return length, image[114*scale:146*scale, 164*scale:196*scale]


def travel(times, widths, down):
    assert len(times) >= 50 and np.all(np.diff(times) > 0)
    grid = np.arange(100, 3000, 1000/60)
    idx = np.searchsorted(times, grid, side="right")-1
    assert idx.min() >= 0 and max(grid-times[idx]) < 180
    pos = widths[idx]
    advancing = 240-pos if down else pos
    assert advancing[0] <= 6 and advancing[-1] >= 235
    assert np.diff(advancing).min() >= -2 and len(np.unique(pos)) > 30
    # Measure the first time the fill comes within 2 pt of its final position.
    settle = float(grid[np.nonzero(advancing >= (234 if down else 237))[0][0]])
    assert 2280 <= settle <= 2690, settle
    return pos, round(settle)


def mac(folder, theme):
    source = folder.name
    data = json.loads((folder/"input.json").read_text())
    assert data["scale"] == 2 and not any(data[k] for k in ("increaseContrast", "reduceMotion", "reduceTransparency"))
    times = np.array(data["frames"])
    assert np.isfinite(times).all() and (np.diff(times) > 0).all()
    bar, wheel = crops(folder, len(times))
    events = {e["name"]: e for e in data["events"]}
    assert [e["name"] for e in data["events"]] == list(PHASES)
    last, stills = -1, {}
    for name, e in events.items():
        assert e["state"] == PHASES[name] and last <= e["ms"] < e["end"] <= e["readEnd"]
        last = e["readEnd"]
        row = json.loads((folder/f"{name}.json").read_text())
        stills[name] = still(folder, name, 2, name, row, source)
    face = read_rgb(folder, "full")[70*2, 150]
    if data["key"]:
        assert face[0]-face[2] > 100, face
    else:
        assert np.ptp(face) < 3 and abs(face.mean()-170) < 3, face
    assert events["idle"]["end"]-events["restart"]["ms"] > 2550
    assert np.abs(stills["idle"][1]-stills["interrupt"][1]).mean() < 1
    assert 4 <= stills["restart"][0] < 54
    values, metrics = {}, {}
    angle = np.arange(8)*np.pi/4
    spokes = wheel[:, np.rint(32-22*np.cos(angle)).astype(int),
                   np.rint(32+22*np.sin(angle)).astype(int), 0].astype(float)
    for name in ("up", "down"):
        relative = times-events[name]["ms"]
        mask = (relative >= 55) & (relative <= 3050)
        t = relative[mask]
        lengths = width(bar[mask, 8], 2)
        values[name], settled = travel(t, lengths, name == "down")
        signal = spokes[mask]
        turns = np.unwrap(np.argmax(signal if theme == "dark" else -signal, 1)*np.pi/4)
        assert 3.3 < (turns[-1]-turns[0])/(2*np.pi) < 4.2
        assert np.ptp(signal[t >= 2600], axis=0).max() > 12
        spin = period(t, signal, 650, 950)
        assert abs(spin-800) <= 25
        metrics[name] = dict(settleMs=settled, spinnerMs=spin)
    # A canceled timer must not change the bar even briefly after its old deadline.
    mask = (times >= events["interrupt"]["ms"]+350) & (times <= events["idle"]["end"])
    if mask.any():
        assert np.max(abs(width(bar[mask, 8], 2)-119)) <= 2
    # Join complete three-second runs on their own command timestamps.
    segments = []
    for n, name in enumerate(("up", "down")):
        relative = times-events[name]["ms"]
        i = np.searchsorted(relative, 0, side="right")-1
        assert i >= 0
        chosen = np.arange(i, np.searchsorted(relative, 3000))
        segments.append((relative[chosen].clip(min=0)+n*3000, bar[chosen], wheel[chosen]))
    return data, values, metrics, tuple(np.concatenate(pair) for pair in zip(*segments))


def linux_run(folder, scale, theme):
    data = json.loads((folder/"input.json").read_text())
    assert data["scale"] == scale and folder.name == f'{data["backend"]}-{scale}'
    result = {}
    samples = data["samples"]
    assert len(samples) == 22
    for phase in ("known", "restart", "interrupt", "idle"):
        sample = samples[phase]
        result[phase] = still(folder, phase, scale, phase, sample["nodes"], "linux")[0]
    assert 10 < result["restart"] < 95 and samples["idle"]["seconds"] >= 2
    for phase in ("up", "down", "stepped"):
        positions, wheels = [], []
        for i, offset in enumerate((.2, .7, 1.2, 1.7, 2.15, 2.7)):
            name = f"{phase}-{i}"
            sample = samples[name]
            assert offset-.01 <= sample["seconds"] < offset+.16 and sample["seconds"] <= sample["readEnd"]
            length, wheel = still(folder, name, scale, phase, sample["nodes"], "linux")
            positions.append(length)
            wheels.append(wheel)
            if phase == "stepped":
                assert sample["nodes"]["Download"]["value"] == min(1., i/4)
        if phase == "stepped":
            assert np.ptp(wheels, axis=0).max() == 0
            assert np.max(abs(np.array(positions)-[4, 59, 119, 179, 239, 239])) <= 2
        else:
            assert np.ptp(wheels, axis=0).max() > 15
            ordered = positions[::-1] if phase == "down" else positions
            assert ordered[0] <= 5 and ordered[-1] >= 238 and np.diff(ordered).min() > 5, positions
        result[phase] = positions
    adapter = next(line.split("=", 1)[1].strip() for line in (folder/"vulkan.txt").read_text().splitlines()
                   if line.strip().startswith("deviceName"))
    return dict(appearance=theme, adapter=adapter, widthsPt=result)


def verify(root, linux=None, video=False):
    if linux:
        return {f"{backend}-{s}": linux_run(root/f"{backend}-{s}", s, linux)
                for backend in ("x11", "wayland") for s in (1, 2)}
    report = {}
    for theme in ("light", "dark"):
        native, expected, swift, top = mac(root/theme/"swiftui", theme)
        actual, observed, rust, bottom = mac(root/theme/"gpui", theme)
        assert native["os"] == actual["os"] and native["key"] == actual["key"]
        error = {name: round(float(abs(expected[name]-observed[name]).mean()), 3) for name in expected}
        assert max(error.values()) < 6, error
        report[theme] = dict(os=native["os"], key=native["key"], swiftui=swift, gpui=rust, meanErrorPt=error)
        if video:
            movie(root, theme, [top, bottom], duration=6000, poster=45)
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
    print("Timed progress, countdown and interruption checks passed", args.linux or "macOS", args.root)
