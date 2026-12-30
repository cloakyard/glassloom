"""Reconstruct Windows scroll offsets from lossless client readbacks."""
import argparse
from hashlib import sha256
from itertools import groupby
import json
import lzma
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
SHAPE = (352, 520, 3)
COLORS = np.frombuffer(bytes.fromhex(
    "34538b dc8d62 408982 f1ce81 84456f 63acc1 b85053 88a85d 645789 e4bca5"
), dtype=np.uint8).reshape(10, 3)
CENTERS = (100, 260, 420)
DRAGS = (("forward", 260, -12), ("reverse", 100, 10), ("catch", 420, -13), ("cancel", 260, -10))


def raw_frames(source, hashes):
    for i, digest in enumerate(hashes):
        with Image.open(source / f"frame-{i}.png") as image:
            assert image.mode == "RGB" and image.size == (520, 352)
            data = image.tobytes()
        assert sha256(data).hexdigest() == digest
        yield data


def pack(source, folder, theme):
    trace = json.loads((source / "trace.json").read_text())
    assert set(trace) == {"binary", "windows", "arch", "skipped", "events", "reads", "hashes"}
    with lzma.open(folder / f"{theme}.rgb.xz", "wb", preset=2) as archive:
        for frame in raw_frames(source, trace["hashes"]):
            archive.write(frame)
    (folder / f"{theme}.json").write_text(json.dumps(trace, separators=(",", ":")) + "\n")


def measure(image):
    # Infer offset from the first band and its visible height. Validate all
    # 352 pixels on both sides without consulting event or lens coordinates.
    matches = np.all(COLORS == image[0, 8], axis=1)
    assert matches.sum() == 1
    first = int(matches.argmax())
    height = np.all(image[:, 8] == COLORS[first], axis=1).sum()
    assert 1 <= height <= 96
    offset = int(96 * (first + 1) - height)
    assert 0 <= offset <= 960 - 352
    expected = COLORS[(np.arange(352) + offset) // 96]
    for x in (8, 511):
        assert np.array_equal(image[:, x], expected), (x, offset)
    faces = np.stack([image[146:198, x-14:x+14] for x in CENTERS])
    return offset, faces.astype(np.int16)


def pixels(folder, theme, hashes):
    assert len(set(hashes)) == len(hashes)
    offsets, bodies = [], []
    with lzma.open(folder / f"{theme}.rgb.xz") as f:
        for digest in hashes:
            raw = f.read(int(np.prod(SHAPE)))
            assert sha256(raw).hexdigest() == digest
            offset, faces = measure(np.frombuffer(raw, dtype=np.uint8).reshape(SHAPE))
            offsets.append(offset)
            bodies.append(faces)
        assert not f.read(1)
    return np.array(offsets), np.stack(bodies)


def event_times(events):
    expected = []
    for label, x, dy in DRAGS:
        for i in range(7):
            expected.append((label, "move" if i else "down", x, 172 + i*dy))
        expected.append((label, "cancel" if label == "cancel" else "up", x, 172 + 6*dy))
        if label == "catch":
            expected.extend([("catch", action, x, 172) for action in ("catch", "lift")])
    times = {}
    last = 0
    for row, spec in zip(events, expected, strict=True):
        name, action, time, x, y = row
        assert (name, action, x, y) == spec and time > last
        times[name, action] = last = time
    return times


def grade(trace, offsets, bodies, theme):
    assert trace["arch"] == "ARM64" and trace["skipped"] == 0
    events = event_times(trace["events"])
    phases = [(label, list(rows)) for label, rows in groupby(trace["reads"], lambda row: row[0])]
    assert [label for label, _ in phases] == [
        "start", "forward-rest", "forward-end", "reverse-rest", "reverse-end",
        "catch", "catch-held", "catch-rest", "catch-end", "cancel-rest", "cancel-end"
    ]
    order = {}
    previous = -1
    for _, start, end, frame in trace["reads"]:
        assert previous <= start < end and type(frame) is int
        assert order.setdefault(frame, len(order)) == frame
        previous = end
    assert len(order) == len(offsets)
    readings = dict(phases)
    ids = {key: [r[3] for r in rows] for key, rows in phases}
    assert ids["start"] == [0] and offsets[0] == 0
    assert readings["start"][0][2] < events["forward", "down"]
    # Moving the exposed bands alone must not count as a lens update.
    bare = COLORS[(offsets[:, None] + np.arange(146, 198)) // 96]
    error = abs(bodies - bare[:, None, :, None, :]).mean(axis=(2, 3, 4))
    assert (error > 1).all()
    # The same flat orange backdrop gives opposite brightness order in
    # Light and Dark. Do not allow a duplicated appearance to count twice.
    sign = 1 if theme == "light" else -1
    assert (sign * np.diff(bodies[0].mean(axis=(1, 2, 3))) > 5).all()

    def check_window(key, after, before, span):
        rows = readings[key]
        assert after <= rows[0][1] < rows[-1][2] <= before
        assert rows[-1][2] - rows[0][1] >= span, key

    report = {"reads": len(trace["reads"]), "uniqueFrames": len(offsets)}
    deltas = []
    position = 0
    for j, (label, _, dy) in enumerate(DRAGS):
        rest, end = label + "-rest", label + "-end"
        release = events[label, "cancel" if label == "cancel" else "up"]
        deadline = events[DRAGS[j+1][0], "down"] if j < 3 else float("inf")
        check_window(rest, events.get((label, "lift"), release), readings[end][0][1], 500 if j >= 2 else 2400)
        assert len(ids[end]) == 1 and readings[end][0][2] < deadline
        assert ids[rest][-1] == ids[end][0]
        key = "catch" if label == "catch" else rest
        frames = ids[key]
        y = offsets[frames]
        direction = -np.sign(dy)
        assert (np.diff(y) * direction >= 0).all()
        assert (y[0] - position) * direction >= 5 * abs(dy)
        position = int(offsets[ids[end][0]])
        if label == "cancel":
            assert len(set(frames)) == 1 and position == report["catch"]["end"] - 6 * dy
            report[label] = {"end": position, "unchangedReads": len(frames)+1}
            continue
        # Compare consecutive readbacks, including frames reused from a
        # previous gesture. An archive's first-seen order is not a timeline.
        distance = abs((y[1:] + 172 + 48) % 96 - 48)
        step = abs(np.diff(y))
        pairs = np.flatnonzero((step >= 2) & (step <= 13) & (distance < 20))
        assert len(pairs) >= (1 if label == "catch" else 5)
        for index in pairs:
            change = abs(bodies[frames[index+1]] - bodies[frames[index]]).mean(axis=(1, 2, 3))
            assert (change > 0).all(), (label, index, change)
            deltas.append(change)
        measures = {"first": int(y[0]), "end": position, "distinctOffsets": len(set(frames)),
                    "lensPairs": len(pairs)}
        if label == "catch":
            touch = events[label, "catch"]
            check_window(key, release, touch, 130)
            check_window("catch-held", touch, events[label, "lift"], 250)
            held = ids["catch-held"]
            assert y[-1] - y[0] >= 30 and y[-1] <= offsets[held[0]]
            assert (np.diff(offsets[held]) >= 0).all()
            assert len(set(ids[rest] + held[-4:])) == 1
            settled = held.index(held[-1])
            measures.update(beforeCatch=int(y[-1]), firstHeld=int(offsets[held[0]]),
                            firstStableReadMs=round(readings["catch-held"][settled][2] - touch, 3),
                            steadyHeldReads=len(held)-settled)
        else:
            assert len(set(frames)) >= 30 and (y[-1] - y[0]) * direction >= 100
            settled = frames.index(frames[-1])
            time = readings[key][settled][2]
            assert time - release > 500 and readings[end][0][2] - time >= 250
            measures.update(firstStableReadMs=round(time-release, 3))
        report[label] = measures
    report["minChangeRGB"] = np.min(deltas, axis=0).round(3).tolist()
    return report


def verify(folder):
    reports = {}
    for theme in ("light", "dark"):
        trace = json.loads((folder / f"{theme}.json").read_text())
        for key in ("windows", "binary", "arch"):
            assert reports.setdefault(key, trace[key]) == trace[key]
        reports[theme] = grade(trace, *pixels(folder, theme, trace["hashes"]), theme)
    return reports


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--pack", type=Path)
    cli.add_argument("--folder", type=Path, default=HERE)
    args = cli.parse_args()
    if args.pack:
        if args.folder.resolve() == HERE:
            cli.error("Select a fresh output folder")
        args.folder.mkdir(exist_ok=True, parents=True)
        for theme in ("light", "dark"):
            pack(args.pack / theme, args.folder, theme)
    report = verify(args.folder)
    summary = args.folder / "results.json"
    if args.pack:
        summary.write_text(json.dumps(report, indent=2) + "\n")
    assert report == json.loads(summary.read_text())
    for theme in ("light", "dark"):
        t = report[theme]
        print(theme, t["reads"], "client reads, catch", t["catch"])


if __name__ == "__main__":
    main()
