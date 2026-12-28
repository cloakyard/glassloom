"""Match the first Clear draw and subsequent strengths at three capsule sizes in each frame."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
from shutil import copyfile

import numpy as np
from PIL import Image

from drawing_capture import read

ROOT = Path(__file__).resolve().parents[1]
OPTICS = ROOT/"evidence/interaction/clear-capsules/after"
ARCHIVE = OPTICS.parent/"timing"
LINUX = ("x11-1", "x11-2", "wayland-1", "wayland-2")
THEMES = ("light", "dark")
STATES = ("clear", "quarter", "regular", "frosted", "return", "bare", "clear")


def samples(path, mac, scale):
    if mac and (path/"frames.bgra").exists():
        return np.fromfile(path/"frames.bgra", np.uint8).reshape(-1, 720, 8, 4)[..., 2::-1]
    with Image.open(path/"strips.png") as image:
        assert image.height == 360*scale and image.width % (4*scale) == 0
        return np.stack(np.split(np.asarray(image.convert("RGB")), image.width//(4*scale), axis=1))


def stable_interval(times, indices, matches, handled):
    # For screenshots the sampled instant lies somewhere within the grab.
    # A last stale grab's start and a first stable grab's end bound the change.
    assert len(indices) and matches[indices[-1]], "destination never reached"
    stale = indices[~matches[indices]]
    stable = indices if not len(stale) else indices[indices > stale[-1]]
    lower = max(0., times[stale[-1], 0]-handled) if len(stale) else 0.
    upper = times[stable[0], 1]-handled
    assert 0 <= lower <= upper
    return [round(float(lower), 2), round(float(upper), 2)]


def preparation(logs, prepared):
    workers = re.findall(r"^glass-worker launch_us=\d+$", logs, re.M)
    submissions = re.findall(r"^glass-prepared 16x16 submit_us=(\d+)$", logs, re.M)
    ready = re.findall(r"^glass-ready (\w+)$", logs, re.M)
    if not prepared:
        assert not (workers or submissions or ready), "cold run used a preparation worker"
        return {}
    assert len(workers) == len(submissions) == 1, "expected one shared preparation draw"
    assert ready == ["true"], "the first live draw did not reuse a prepared target"
    assert logs.index("glass-prepared ") < logs.index("chart-input 1 ") < logs.index("glass-ready "), \
        "preparation must finish before the first key"
    return {"worker_submit_ms": round(int(submissions[0])/1000, 2)}


def grade(path, theme, engine, general=False, prepared=False):
    mac = engine == "swiftui"
    scale = 2 if mac else int(engine[-1])
    info = json.loads((path/"timing.json").read_text())
    assert info["scale"] == scale and info["backend"] == engine.split("-")[0]
    if mac:
        assert info["appearance"] == "NSAppearanceName"+("DarkAqua" if theme == "dark" else "Aqua")
        assert info["active"] and info["key"] and info["os"]
        assert not any(info[k] for k in ("increaseContrast", "reduceTransparency", "reduceMotion"))
        times = np.asarray(info["presentation_ms"])[:, None].repeat(2, 1)
    else:
        assert info["appearance"] == theme
        times = np.asarray(info["samples_ms"])
    frames = samples(path, mac, scale).astype(np.int16)
    assert times.shape == (len(frames), 2) and np.all(times[1:, 0] >= times[:-1, 1])
    assert np.all(times[:, 0] <= times[:, 1]) and (mac or np.all(times[:, 0] < times[:, 1]))
    ranges = [(y-h//2, y+h//2) for y, h in ((60, 32), (180, 48), (300, 64))]

    def errors(reference):
        return np.stack([abs(frames[:, lo*scale:hi*scale]-reference[lo*scale:hi*scale]).mean(axis=(1, 2, 3))
                         for lo, hi in ranges], axis=1)

    def reference(state):
        file = OPTICS/theme/engine/(state+".png")
        if mac:
            return read(file, 2)[:, 556:564]
        with Image.open(file) as image:
            return np.array(image.convert("RGB"), dtype=np.int16)[:, 278*scale:282*scale]

    bare = reference("bare")
    for y in (8, 128, 248):
        delta = frames[:, y*scale:(y+2)*scale] - bare[y*scale:(y+2)*scale]
        assert np.abs(delta).mean(axis=(1, 2, 3)).max() <= (3 if mac else 0), (path, "exposed backdrop")
    states = tuple(s for s in STATES if not mac or s != "quarter")
    events = info["events"]
    assert [event["state"] for event in events] == list(states)
    pre = np.flatnonzero(times[:, 1] < events[0]["sent_ms"])
    assert len(pre) and errors(reference("bare"))[pre[-1]].max() <= (3 if mac else 0)
    rows = []
    for i, event in enumerate(events):
        sent, handled = event["sent_ms"], event["handled_ms"]
        until = events[i+1]["sent_ms"] if i+1 < len(events) else np.inf
        assert sent <= handled < until
        ids = np.flatnonzero((times[:, 0] >= handled) & (times[:, 1] < until))
        assert len(ids), (path, event)
        state = "clear" if event["state"] == "return" else event["state"]
        # The independently saved still anchors the destination even if the entire
        # recording is stale. ScreenCaptureKit's stream and still apply slightly
        # different color conversions, so use the final stream frame for timing.
        assert errors(reference(state))[ids[-1]].max() <= (3 if mac else 0), (path, state)
        goal = frames[ids[-1]] if mac else reference(state)
        matches = np.all(errors(goal) <= (.5 if mac else 0), axis=1)
        assert not matches[pre[-1]], (path, "indistinguishable transition", state)
        interval = stable_interval(times, ids, matches, handled)
        rows.append(dict(state=event["state"], input_ms=round(handled-sent, 2), stable_ms=interval))
        pre = ids

    result = {"events": rows}
    if not mac:
        logs = (path/"window.log").read_text()
        inputs = re.findall(r"^chart-input (\d+) (\d+)$", logs, re.M)
        assert [int(state) for state, _ in inputs] == [1, 2, 3, 4, 5, 0, 1], (path, inputs)
        epochs = [int(timestamp) - round(event["handled_ms"] * 1000)
                  for (_, timestamp), event in zip(inputs, events, strict=True)]
        assert len(set(epochs)) == 1, (path, "input clock mismatch")
        builds = re.findall(r"^glass-pipeline ordinary=(true|false) build_us=(\d+)$", logs, re.M)
        assert len(builds) == 1 and builds[0][0] == ("false" if general else "true"), (path, builds)
        assert "llvmpipe" in (path/"vulkan.txt").read_text()
        result["pipeline_build_ms"] = round(int(builds[0][1])/1000, 2)
        result.update(preparation(logs, prepared))
    return result


def record(root, first_mac, repeat_mac, linux):
    for theme in THEMES:
        for order, mac in (("first", first_mac), ("repeat", repeat_mac)):
            directory = root/"mac"/order/theme/"swiftui"
            directory.mkdir(parents=True, exist_ok=True)
            source = mac/theme/"swiftui"
            copyfile(source/"timing.json", directory/"timing.json")
            strip = samples(source, True, 2)
            Image.fromarray(np.concatenate(strip, axis=1)).save(directory/"strips.png")
        for order in ("first", "repeat"):
            for mode in ("general", "ordinary"):
                for engine in LINUX:
                    relative = Path(order)/mode/theme/engine
                    (root/relative).mkdir(parents=True, exist_ok=True)
                    for name in ("timing.json", "strips.png", "window.log", "vulkan.txt"):
                        copyfile(linux/relative/name, root/relative/name)


def study(root):
    result = {}
    for theme in THEMES:
        result[theme] = {"swiftui": {order: grade(root/"mac"/order/theme/"swiftui", theme, "swiftui")
                                     for order in ("first", "repeat")}}
        for engine in LINUX:
            result[theme][engine] = {order: {mode: grade(root/order/mode/theme/engine, theme, engine, mode == "general")
                                            for mode in ("general", "ordinary")} for order in ("first", "repeat")}
    return result


def settled_hashes(directory):
    hashes = {}
    for theme in THEMES:
        for engine in LINUX:
            for state in dict.fromkeys(STATES):
                relative = Path(theme)/engine/(state+".png")
                with Image.open(directory/relative) as actual, Image.open(OPTICS/relative) as expected:
                    rgb = actual.convert("RGB").tobytes()
                    assert actual.size == expected.size and rgb == expected.convert("RGB").tobytes(), relative
                    hashes[str(relative)] = sha256(rgb).hexdigest()
    return hashes


def slider_presses(archive, sources=None):
    silhouette = runpy.run_path(str(Path(__file__).with_name("verify-slider-linux.py")))["silhouette"]
    rows = {}
    for i, version in enumerate(("before", "after")):
        for order in ("forward", "reverse"):
            for backend in ("x11", "wayland"):
                for mode in ("direct", "intermediate"):
                    key = Path(order)/backend/mode
                    path = archive/version/key
                    if sources:
                        path.mkdir(parents=True, exist_ok=True)
                        for name in ("pointer.json", "press.png", "back.json"):
                            copyfile(sources[i]/key/name, path/name)
                    trace = json.loads((path/"pointer.json").read_text())
                    previous = json.loads((path/"back.json").read_text())
                    assert trace["backend"] == backend and trace["scale"] == 2
                    assert previous["value"] == 95 and previous["focused"]
                    assert trace["events"][0] == {"event": "press", "value": 75, "focused": True}
                    x, width, white = silhouette(path, "press", 2)
                    stale = abs(x - (55 + 2.5*95)) <= 1
                    if version == "after":
                        assert not stale, (path, "first press still shows the previous thumb")
                    if stale:
                        assert 15 <= width <= 20 and white >= 80
                    else:
                        assert abs(x - (55 + 2.5*75)) <= 1 and 22 <= width <= 27 and white < 10
                    rows[str(Path(version)/key)] = dict(center_pt=x, width_pt=width, stale=stale)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?", default=ARCHIVE)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--mac", action="store_true")
    mode.add_argument("--linux", choices=THEMES)
    mode.add_argument("--record", type=Path, nargs=3, metavar=("FIRST_MAC", "REPEAT_MAC", "LINUX"))
    mode.add_argument("--record-settled", type=Path, metavar="LINUX")
    mode.add_argument("--record-press", type=Path, nargs=2, metavar=("BEFORE", "AFTER"))
    mode.add_argument("--check-recorded", action="store_true")
    pipeline = parser.add_mutually_exclusive_group()
    pipeline.add_argument("--general", action="store_true")
    pipeline.add_argument("--prepared", action="store_true")
    args = parser.parse_args()
    if (args.prepared or args.general) and not args.linux:
        parser.error("--prepared and --general require --linux")
    if args.mac:
        for theme in THEMES:
            print(theme, grade(args.directory/theme/"swiftui", theme, "swiftui"))
    elif args.linux:
        for engine in LINUX:
            print(engine, grade(args.directory/engine, args.linux, engine, args.general, args.prepared))
    elif args.record_settled:
        (args.directory/"settled-rgb.json").write_text(json.dumps(settled_hashes(args.record_settled), indent=2)+"\n")
    elif args.record_press:
        presses = args.directory/"slider-press"
        rows = slider_presses(presses, args.record_press)
        (presses/"results.json").write_text(json.dumps(rows, indent=2)+"\n")
        copyfile(args.record_press[1]/"summary.json", presses/"load-summary.json")
    else:
        if args.record:
            record(args.directory, *args.record)
        scores = study(args.directory)
        output = args.directory/"results.json"
        if args.check_recorded:
            assert scores == json.loads(output.read_text())
            assert settled_hashes(OPTICS) == json.loads((args.directory/"settled-rgb.json").read_text())
            presses = args.directory/"slider-press"
            assert slider_presses(presses) == json.loads((presses/"results.json").read_text())
        else:
            output.write_text(json.dumps(scores, indent=2)+"\n")
        for theme in THEMES:
            for engine in LINUX:
                print(theme, engine, {order: [r["events"][0]["stable_ms"] for r in pair.values()]
                                      for order, pair in scores[theme][engine].items()})
