#!/usr/bin/env python3
"""Measure switch lift using window screenshots and the paired macOS recordings."""
import argparse
import json
from pathlib import Path
import re
import runpy
import subprocess

import numpy as np
from PIL import Image

from switch_recording import Recording

REFERENCE = Path(__file__).resolve().parents[1]/"evidence/interaction/switch"


def rest(frame, scale):
    white = np.flatnonzero(frame[26*scale].min(axis=1) > 235)
    assert 31*scale <= len(white) <= 33*scale and np.all(np.diff(white) == 1)
    assert abs((white[0]+white[-1]+1)/(2*scale)-31) <= 1


def lift(frames, times, scale):
    # White core loss is an early landmark, not the end of the lift.
    assert len(times) == len(frames) >= 5
    assert np.all(times[:, 0] <= times[:, 1]) and np.all(times[1:, 0] > times[:-1, 1])
    line = frames[:, 26*scale]
    white = (line.min(axis=2) > 235).sum(axis=1)
    assert not white[-1]
    row = frames[-1, 25*scale:27*scale].mean(axis=(0, 2))
    left, right = int(row[:40*scale].argmin()), 40*scale+int(row[40*scale:].argmin())
    assert abs((left+right+1)/(2*scale)-31) < 2 and 48 <= (right-left)/scale <= 53
    core = line[:, 22*scale:40*scale].mean(axis=(1, 2))
    assert 75 < core[-1] < 175
    fraction = (255-core)/(255-core[-1])

    def sustained(mask):
        assert mask[-1]
        i = int(np.flatnonzero(~mask)[-1]+1) if not mask.all() else 0
        return [round(float(v), 2) for v in times[i]]

    return dict(core_gone_ms=sustained(white == 0), halfway_ms=sustained(fraction >= .5),
                near_held_ms=sustained(fraction >= .95),
                intermediate_samples=int(((fraction >= .1) & (fraction < .9)).sum()),
                rim_span_pt=(right-left)/scale)


def recording(root, theme, app):
    phases = runpy.run_path(str(Path(__file__).with_name("verify-switch.py")))["PHASES"]
    return Recording(root/theme/app, theme, phases)


def mac(root, theme, app):
    run = recording(root, theme, app)
    report = dict(os=run.os)
    for key, phase in (("first", "press"), ("repeat", "press-again")):
        event = run.events[phase]
        assert not event["value"] and event["changes"] == 0
        rest(run.at(phase, -1), 2)
        ids = (run.times >= event["ms"]) & (run.times < event["end"])
        elapsed = run.times[ids]-event["ms"]
        report[key] = lift(run.frames[ids], np.column_stack((elapsed, elapsed)), 2)
    return report


def window(folder, theme, backend, scale, cold, immediate, mode=None, held_reference=None):
    data = json.loads((folder/"lift.json").read_text())
    assert data["backend"] == backend and data["scale"] == scale and data["immediate"] is immediate
    lines = (folder/"window.log").read_text().splitlines()
    assert not any(line.startswith("switch change ") for line in lines)
    traces = [line for line in lines if line.startswith("glass-")]
    target = f"glass-target {360*scale}x{200*scale} direct=true"
    launch = submit = ready = None
    if cold:
        assert traces == [target], traces
    else:
        assert len(traces) == 4 and traces.count(target) == 1, traces
        def trace(pattern):
            matches = [m[1] for line in traces if (m := re.fullmatch(pattern, line))]
            assert len(matches) == 1, traces
            return matches[0]
        launch = int(trace(r"glass-worker launch_us=(\d+)"))
        submit = int(trace(r"glass-prepared 16x16 submit_us=(\d+)"))
        ready = trace(r"glass-ready (true|false)") == "true"
        assert launch > 0 and submit > 0 and (ready or immediate)
        assert traces.index(f"glass-ready {str(ready).lower()}") < traces.index(target)
    adapter = next(line.split("=", 1)[1].strip() for line in (folder/"vulkan.txt").read_text().splitlines()
                   if "deviceName" in line)
    with Image.open(folder/"lift.png") as atlas:
        assert atlas.width == 80*scale
        frames = np.asarray(atlas.convert("RGB")).reshape(-1, 52*scale, 80*scale, 3)
    rest(frames[0], scale)
    assert (int(frames[0, 26*scale, 58*scale, 0]) > 56) == (theme == "dark")
    visible = data["visible_ms"]
    assert 0 < visible[0] < visible[1]
    delay = data["events"][0]["press_ms"]-visible[1]
    assert (0 < delay < 500 if immediate else delay >= 1000)
    report = dict(adapter=adapter, worker_launch_us=launch, prepare_submit_us=submit,
                  reused=ready, visible_ms=visible,
                  press_after_observation_ms=round(delay, 2))
    if "other_appearance" in data:
        report["other_appearance"] = data["other_appearance"]
    if mode:
        assert data["startup"] is (mode in ("contended", "startup", "turn", "submit", "uncapped")), folder
        assert bool(data.get("turn")) == (mode == "turn"), folder
        if not cold:
            if held_reference is None:
                # The original startup studies predate the dark edge stroke.
                with Image.open(REFERENCE/"lift"/"cold"/theme/f"{backend}-{scale}"/"lift.png") as image:
                    original = np.asarray(image)[-104*scale:-52*scale]
            else:
                # A separate, fully warmed window at the same pointer position.
                with Image.open(held_reference/theme/f"{backend}-{scale}"/"lift.png") as image:
                    assert image.size == (360*scale, 200*scale)
                    original = np.asarray(image.convert("RGB"))[74*scale:126*scale, 140*scale:220*scale]
            assert ready or mode == "contended", folder
    if mode in ("submit", "uncapped"):
        report["submission"] = submission(lines, data["events"][0], submit)
    last = visible[1]
    if mode == "turn":
        turn = data["turn"]
        report["turn"] = startup_turn(turn, frames, scale, last)
        last = turn["press_ms"] + turn["release_ms"] + turn["late"][1]
        frames = frames[4:]
    frames = frames[1:]
    held = None
    for key, event in zip(("first", "repeat"), data["events"], strict=True):
        assert event["name"] == key and event["press_ms"] > last
        times = np.array(event["samples_ms"])
        assert 0 < event["sent_ms"] <= times[0, 0] and times[-1, 0] >= 800
        last = event["press_ms"]+times[-1, 1]
        rest(frames[0], scale)
        rest(frames[len(times)+1], scale)
        samples = frames[1:len(times)+1]
        report[key] = lift(samples, times, scale)
        if mode and not cold:
            report[key].update(handoff_metrics(samples, times, scale, original))
            if mode not in ("contended", "uncapped") or key == "repeat":
                check_motion(report[key])
        if key == "repeat" or (not cold and not immediate):
            assert report[key]["intermediate_samples"] >= 2, (folder, key, report[key])
        assert np.array_equal(samples[-1], samples[-2])
        if held is not None:
            assert np.array_equal(held, samples[-1])
        held = samples[-1]
        frames = frames[len(times)+2:]
    assert not len(frames)
    return report


def compare(root, theme, cold, immediate, reference=REFERENCE, mode=None, held_reference=None):
    windows = {f"{backend}-{scale}": window(root/f"{backend}-{scale}", theme, backend, scale, cold, immediate, mode, held_reference)
               for backend in ("x11", "wayland") for scale in (1, 2)}
    return dict(appearance=theme, prepared=not cold, immediate=immediate,
                mac={app: mac(reference, theme, app) for app in ("swiftui", "gpui")}, windows=windows)


def suite(root, reference):
    results = {}
    for theme in ("light", "dark"):
        result = {"mac": {app: mac(reference, theme, app) for app in ("swiftui", "gpui")}}
        for mode in ("cold", "prepared", "early-cold", "early"):
            result[mode] = {}
            for backend in ("x11", "wayland"):
                for scale in (1, 2):
                    name = f"{backend}-{scale}"
                    folder = root/mode/theme/name
                    row = window(folder, theme, backend, scale, mode.endswith("cold"), mode.startswith("early"))
                    # Compare the complete held crop, including the keyline and focus outline.
                    with Image.open(folder/"lift.png") as image:
                        held = np.asarray(image)[-104*scale:-52*scale]
                    with Image.open(root/"cold"/theme/name/"lift.png") as image:
                        assert np.array_equal(held, np.asarray(image)[-104*scale:-52*scale]), folder
                    result[mode][name] = row
        for name, row in result["prepared"].items():
            cold = result["cold"][name]
            assert row["adapter"] == cold["adapter"]
            assert row["first"]["core_gone_ms"][1] < cold["first"]["core_gone_ms"][0]
        results[theme] = result
    return results


def startup_turn(turn, frames, scale, observed):
    # The first image is the off-state reference. The turn begins before
    # either of the two long holds used to check the eventual glass pixels.
    assert 0 < turn["press_ms"]-observed < 500
    right, back = turn["right"], turn["back"]
    assert 205 <= right[0] < right[1] < back[0] < back[1] <= turn["release_ms"] < 500
    assert 400 <= turn["settled"][0] < turn["settled"][1] < turn["late"][0] < turn["late"][1]
    positions = []
    for frame in frames[1:3]:
        row = frame[25*scale:27*scale].mean(axis=(0, 2))
        left, end = int(row[:40*scale].argmin()), 40*scale+int(row[40*scale:].argmin())
        assert 48 <= (end-left)/scale <= 55
        positions.append((left+end+1)/(2*scale)-40)
    assert positions[0] > 4 and positions[1] < positions[0], positions
    rest(frames[3], scale)
    rest(frames[4], scale)
    # Sway includes the pointer. Compare releases at the same coordinate
    # against the independent, fully warmed hold at the end of this window.
    assert np.array_equal(frames[4], frames[-1]), "late release differs from the warm control"
    return dict(press_after_observation_ms=round(turn["press_ms"]-observed, 2),
                center_pt=positions, release_ms=turn["release_ms"], exact_rest_ms=turn["late"])


def handoff_metrics(samples, times, scale, held):
    # A run of identical intermediate crops is a stall, even if the white
    # center is gone. Count distinct deciles and measure full pixel agreement
    # separately from the color landmarks.
    core = samples[:, 26*scale, 22*scale:40*scale].mean(axis=(1, 2))
    fraction = (255-core)/(255-core[-1])
    bins = np.floor(fraction[(fraction >= .1) & (fraction < .9)] * 10)
    matches = np.all(samples == held, axis=(1, 2, 3))
    assert matches[-2:].all(), "held crop differs from the reference window"
    first = int(np.flatnonzero(~matches)[-1]+1) if not matches.all() else 0
    return dict(intermediate_deciles=len(np.unique(bins)), exact_held_ms=times[first].tolist())


def check_motion(row):
    assert row["intermediate_deciles"] >= 2, row
    assert row["core_gone_ms"][1] < row["near_held_ms"][0], row


def submission(lines, event, preparation_us):
    # Both processes read the same system clock. Keep those times separate
    # from the monotonic input and screenshot intervals used for motion.
    spans = [m.groups() for line in lines if (m := re.fullmatch(r"switch submit_us=(\d+)\.\.(\d+)", line))]
    assert len(spans) == 1
    start, end = map(int, spans[0])
    before, after = event["dispatch_us"]
    assert 0 < end-start <= preparation_us
    assert 0 < after-before <= event["sent_ms"]*1000+2
    return dict(duration_us=end-start, dispatch_from_start_us=[before-start, after-start],
                during=start <= before < after <= end)


def check_improvement(row, baseline):
    assert row["adapter"] == baseline["adapter"]
    # Compare disjoint capture intervals. A faster center fade alone
    # cannot pass if the rim still differs from the original held image.
    earlier = baseline["first"]["exact_held_ms"]
    assert row["first"]["exact_held_ms"][1] < earlier[0], (row, earlier)
    return earlier


def handoff(root, reference, specialized=False):
    modes = ("startup", "immediate", "paused", "turn")
    if specialized:
        previous = json.loads((REFERENCE/"handoff"/"results.json").read_text())
        modes += ("uncapped", "submit")
    else:
        modes = ("contended",) + modes
    result = {}
    for theme in ("light", "dark"):
        result[theme] = {"mac": {app: mac(reference, theme, app) for app in ("swiftui", "gpui")}}
        for mode in modes:
            rows = {}
            for backend in ("x11", "wayland"):
                for scale in (1, 2):
                    name = f"{backend}-{scale}"
                    folder = root/mode/theme/name
                    rows[name] = window(folder, theme, backend, scale, False, mode not in ("paused", "turn"), mode)
                    if specialized and mode in ("startup", "immediate"):
                        baseline = previous[theme][mode][name]
                        rows[name]["previous_exact_held_ms"] = check_improvement(rows[name], baseline)
                        rows[name]["previous_core_gone_ms"] = baseline["first"]["core_gone_ms"]
            result[theme][mode] = rows
    if specialized:
        for backend in ("x11", "wayland"):
            assert any(row["submission"]["during"] for theme in result.values()
                       for name, row in theme["submit"].items() if name.startswith(backend+"-")), (
                           backend, "no input dispatched during queue submission")
        # Keep a measured miss as the negative control for the fade limiter.
        assert any(row["submission"]["during"] and row["first"]["intermediate_deciles"] < 2
                   for theme in result.values() for row in theme["uncapped"].values())
    return result


def movie(root, theme, reference, startup=False, specialized=False):
    native = recording(reference, theme, "swiftui")
    panels = []
    before = REFERENCE/"handoff"/"immediate" if specialized else REFERENCE/"lift"/"early"
    folders = ([before, root/"immediate"] if startup
               else [root/"cold", root/"prepared"])
    for mode in folders:
        folder = mode/theme/"x11-2"
        event = json.loads((folder/"lift.json").read_text())["events"][0]
        times = np.array(event["samples_ms"])[:, 1]
        with Image.open(folder/"lift.png") as atlas:
            frames = np.asarray(atlas).reshape(-1, 104, 160, 3)
        panels.append((times, frames[1:len(times)+2]))
    # Quarter speed. Hold only the last completed screenshot at each timestamp.
    path = root/theme
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", "480x104", "-r", "30", "-i", "-", "-c:v", "libx264", "-crf", "14",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path.with_suffix(".mp4"))]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as writer:
        for index in range(-12, 96):
            ms = index*1000/120
            images = [native.at("press", min(ms, 340))]
            images.extend(frames[np.searchsorted(times, ms, side="right")] for times, frames in panels)
            frame = np.concatenate(images, axis=1)
            if index == 30:
                Image.fromarray(frame).save(path.with_suffix(".png"))
            writer.stdin.write(frame.tobytes())
        writer.stdin.close()
        assert writer.wait() == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("theme", nargs="?", choices=("light", "dark"))
    study = parser.add_mutually_exclusive_group()
    study.add_argument("--handoff", action="store_true")
    study.add_argument("--specialized", action="store_true")
    schedule = parser.add_mutually_exclusive_group()
    schedule.add_argument("--submit", action="store_true", help="dispatch without the usual pointer pause and measure queue overlap")
    schedule.add_argument("--startup", action="store_true")
    schedule.add_argument("--startup-turn", action="store_true")
    schedule.add_argument("--immediate", action="store_true")
    parser.add_argument("--cold", action="store_true")
    parser.add_argument("--held-reference", type=Path, help="independent Linux drag windows for exact held pixels")
    parser.add_argument("--native", type=Path, default=REFERENCE)
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--video", action="store_true")
    args = parser.parse_args()
    if args.submit and (args.cold or not args.theme):
        parser.error("--submit needs a prepared window and an appearance")
    if args.handoff or args.specialized:
        result = handoff(args.root, args.native, args.specialized)
        if args.video:
            for theme in result:
                movie(args.root, theme, args.native, startup=True, specialized=args.specialized)
        if args.specialized:
            print("Verified 40 Linux windows and regraded 8 pre-fix submission probes")
        else:
            print("Verified startup and steady switch motion in 40 Linux windows")
    elif args.theme:
        result = compare(args.root, args.theme, args.cold, args.immediate or args.startup or args.submit, args.native,
                         "submit" if args.submit else "turn" if args.startup_turn else "startup" if args.startup else None,
                         args.held_reference)
        for name, row in {**result["mac"], **result["windows"]}.items():
            print(name, "first and repeat white core loss (ms)", row["first"]["core_gone_ms"], row["repeat"]["core_gone_ms"])
    else:
        result = suite(args.root, args.native)
        print("Verified 32 Linux switch windows and both Mac appearances")
        if args.video:
            for theme in result:
                movie(args.root, theme, args.native)
    path = args.root/"results.json"
    if args.check_recorded:
        assert result == json.loads(path.read_text()), path
    else:
        path.write_text(json.dumps(result, indent=2)+"\n")
