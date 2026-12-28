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


def preparation(logs, prepared, interrupt=None):
    workers = re.findall(r"^glass-worker launch_us=\d+$", logs, re.M)
    submissions = re.findall(r"^glass-prepared 16x16 submit_us=(\d+)$", logs, re.M)
    ready = re.findall(r"^glass-ready (\w+)$", logs, re.M)
    if not prepared and not interrupt:
        assert not (workers or submissions or ready), "cold run used a preparation worker"
        return {}
    assert len(workers) == len(submissions) == 1, "expected one shared preparation draw"
    assert ready == (["false"] if interrupt == "before" else ["true"]), "unexpected pipeline handoff"
    first = logs.index("chart-input 1 ")
    done = logs.index("glass-prepared ")
    draw = logs.index("glass-ready ")
    if interrupt:
        second = logs.index("chart-input 0 " if interrupt == "dismiss" else "chart-input 2 ")
        assert logs.index("glass-worker ") < first < done, "first input must interrupt preparation"
        if interrupt == "before":
            assert first < draw < second, "baseline must attempt a blocking draw"
        else:
            assert first < second < done < draw, "both inputs must precede a single prepared draw"
            if interrupt == "dismiss":
                assert done < logs.index("chart-input 1 ", second) < draw, "dismissed lens reappeared"
    else:
        assert done < first < draw, "preparation must finish before the first key"
    return {"worker_submit_ms": round(int(submissions[0])/1000, 2)}


def check_tints(frames, bare, spans, scale, theme, dismiss):
    """Check the neutral endpoint fit on every lens, skipping the antialiased edge."""
    # The flat calibration maps black and white to these 8-bit values. One
    # alpha blend can differ by a code value on the intermediate stripes.
    endpoints = [(32, 255)]
    if not dismiss:
        endpoints.append((70, 255) if theme == "light" else (32, 214))
    inside = np.concatenate([np.arange((lo+2)*scale, (hi-2)*scale) for lo, hi in spans])
    source = bare[inside].astype(float)
    errors = []
    for low, high in endpoints:
        expected = np.rint(low + (high-low)*source/255)
        errors.append(abs(frames[:, inside] - expected).max(axis=(1, 2, 3)))
    assert np.min(errors, axis=0).max() <= 1, "unexpected tint or inconsistent lens strengths"
    labels = np.argmin(errors, axis=0)
    assert np.all(np.diff(labels) >= 0), "reverted to the first tint"
    return labels


def submission_timing(logs):
    """Follow the first live frame after the second key, including surface acquisition."""
    def spans(name):
        return [(int(a), int(b)) for a, b in re.findall(
            rf"^preparation {name}_us=(\d+)\.\.(\d+)$", logs, re.M)]

    second = int(re.findall(r"^chart-input \d+ (\d+)$", logs, re.M)[1])
    (begin, end), = spans("probe")
    assert second < begin < end, "input arrived after private submission started"
    waits = spans("yield")
    assert len(waits) <= 1 and all(a <= b <= begin for a, b in waits)
    frames = list(zip(spans("acquire"), spans("submit"), spans("present"), strict=True))
    previous = 0
    for (a, b), (c, d), (e, f) in frames:
        assert previous <= a <= b <= c <= d <= e <= f, "invalid live frame order"
        previous = f
    assert previous >= second, "missing follow-up presentation"
    live = next(row for row in frames if row[0][0] >= second)
    start, finish = live[0][0], live[-1][-1]
    overlap = max(0, min(end, finish) - max(begin, start))
    return dict(probe_ms=(end-begin)/1000, yield_ms=sum(b-a for a, b in waits)/1000,
                overlap_ms=overlap/1000, present_ms=(finish-second)/1000)


def grade(path, theme, engine, general=False, prepared=False, interrupt=None):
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
    if interrupt == "dismiss":
        states = ("clear", "bare", *states)
    events = info["events"]
    assert [event["state"] for event in events] == list(states)
    pre = np.flatnonzero(times[:, 1] < events[0]["sent_ms"])
    assert len(pre) and errors(reference("bare"))[pre[-1]].max() <= (3 if mac else 0)
    rows = []
    for i, event in enumerate(events):
        sent, handled = event["sent_ms"], event["handled_ms"]
        until = events[i+1]["sent_ms"] if i+1 < len(events) else np.inf
        assert sent <= handled < until
        if interrupt and i == 0:
            # The first reveal is superseded. Separate initial feedback from
            # the final pixels so that a temporary tint never counts as glass.
            assert 60 <= until - sent < 150, "expected two rapid key presses"
            burst = np.flatnonzero((times[:, 0] >= handled) & (times[:, 1] < events[2]["sent_ms"]))
            changed = np.all(errors(bare) > 0, axis=1)
            clear = np.any(errors(reference("clear")) == 0, axis=1)
            quarter = np.all(errors(reference("quarter")) == 0, axis=1)
            updated = quarter.copy()
            if interrupt != "before":
                temporary = burst[~np.all(errors(bare)[burst] == 0, axis=1) & ~quarter[burst]]
                if len(temporary):
                    labels = check_tints(frames[temporary], bare, ranges, scale, theme, interrupt == "dismiss")
                    updated[temporary] = labels == 1
            if interrupt == "dismiss":
                assert not (clear[burst] | quarter[burst]).any(), "cancelled lens was presented"
                rows.append(dict(state="dismissed", input_ms=round(handled-sent, 2)))
                continue
            feedback = stable_interval(times, burst, changed, handled)
            reached = burst[quarter[burst]]
            assert len(reached) and quarter[burst[burst >= reached[0]]].all(), "stale Quarter"
            if interrupt == "after":
                assert not clear[burst].any(), "superseded Clear lens was presented"
                assert changed[burst[burst < reached[0]]].any(), "missing interim feedback"
            rows.append(dict(state="interrupted", input_ms=round(handled-sent, 2), feedback_ms=feedback,
                             quarter_ms=stable_interval(times, burst, quarter, handled)))
            if interrupt == "after":
                second = events[1]["handled_ms"]
                following = burst[times[burst, 0] >= second]
                rows[-1]["retarget_ms"] = stable_interval(times, following, updated, second)
            continue
        ids = np.flatnonzero((times[:, 0] >= handled) & (times[:, 1] < until))
        assert len(ids), (path, event)
        state = "clear" if event["state"] == "return" else event["state"]
        # The independently saved still anchors the destination even if the entire
        # recording is stale. ScreenCaptureKit's stream and still apply slightly
        # different color conversions, so use the final stream frame for timing.
        assert errors(reference(state))[ids[-1]].max() <= (3 if mac else 0), (path, state)
        goal = frames[ids[-1]] if mac else reference(state)
        matches = np.all(errors(goal) <= (.5 if mac else 0), axis=1)
        if interrupt == "dismiss" and i == 1:
            # A very fast Escape can arrive before even the tint is shown.
            reached = ids[matches[ids]]
            assert len(reached) and matches[ids[ids >= reached[0]]].all(), "stale redraw after Escape"
        else:
            assert not matches[pre[-1]], (path, "indistinguishable transition", state)
        interval = stable_interval(times, ids, matches, handled)
        rows.append(dict(state=event["state"], input_ms=round(handled-sent, 2), stable_ms=interval))
        pre = ids

    result = {"events": rows}
    if not mac:
        logs = (path/"window.log").read_text()
        inputs = re.findall(r"^chart-input (\d+) (\d+)$", logs, re.M)
        expected = [1, 2, 3, 4, 5, 0, 1]
        if interrupt == "dismiss":
            expected = [1, 0, *expected]
        assert [int(state) for state, _ in inputs] == expected, (path, inputs)
        epochs = [int(timestamp) - round(event["handled_ms"] * 1000)
                  for (_, timestamp), event in zip(inputs, events, strict=True)]
        assert len(set(epochs)) == 1, (path, "input clock mismatch")
        builds = re.findall(r"^glass-pipeline ordinary=(true|false) build_us=(\d+)$", logs, re.M)
        assert len(builds) == 1 and builds[0][0] == ("false" if general else "true"), (path, builds)
        assert "llvmpipe" in (path/"vulkan.txt").read_text()
        result["pipeline_build_ms"] = round(int(builds[0][1])/1000, 2)
        result.update(preparation(logs, prepared, interrupt))
        if interrupt and "preparation acquire_us=" in logs:
            result["submission"] = submission_timing(logs)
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
    pipeline.add_argument("--interrupt", dest="interrupt", action="store_const", const="after")
    pipeline.add_argument("--interrupt-baseline", dest="interrupt", action="store_const", const="before")
    pipeline.add_argument("--dismiss", dest="interrupt", action="store_const", const="dismiss")
    args = parser.parse_args()
    if (args.prepared or args.general or args.interrupt) and not args.linux:
        parser.error("pipeline options require --linux")
    if args.mac:
        for theme in THEMES:
            print(theme, grade(args.directory/theme/"swiftui", theme, "swiftui"))
    elif args.linux:
        for engine in LINUX:
            print(engine, grade(args.directory/engine, args.linux, engine, args.general, args.prepared, args.interrupt))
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
