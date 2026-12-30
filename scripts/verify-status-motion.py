#!/usr/bin/env python3
"""Compare the detached Mac status menu and panel to SwiftUI, including a held drag."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/verification/status-mac/motion"
PROFILES = ("swiftui-menu", "glass-menu", "swiftui-panel", "glass-panel")
COMMANDS = ["Take Photo", "Scan Document", "Add Sketch"]


def require(condition, *context):
    if not condition:
        raise ValueError(*context)


def compact(raw, out):
    report = json.loads((raw / "report.json").read_bytes())
    kind = report["kind"]
    times = report.pop("times")
    frames = np.memmap(raw / "frames.bgra", mode="r", dtype=np.uint8).reshape(len(times), 200, 336, 4)
    out.mkdir(parents=True)
    # Preserve one alpha sample every four points and every presentation time.
    alpha = frames[:, ::4, ::4, 3]
    Image.fromarray(alpha.reshape(len(times), -1)).save(out / "alpha.png")
    for event in report["events"]:
        if event["action"] in ("open", "skip", "dragged"):
            index = np.searchsorted(times, event["ms"]) - 1
            require(index >= 0, kind, "missing frame")
            Image.fromarray(frames[index, :, :, 2::-1]).save(out / (event["action"] + ".png"))
        event["ms"] = round(event["ms"], 3)
    if kind.endswith("menu"):
        log = kind + ".log" if kind.startswith("swiftui") else "actions.tsv"
        report["actions"] = (raw / log).read_text().splitlines()
    (out / "times.json").write_text(json.dumps([round(t, 3) for t in times]) + "\n")
    (out / "events.json").write_text(json.dumps(report, indent=2) + "\n")


def capture(program, out):
    source = ROOT / "reference/interaction"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        reference, driver = root / "Reference", root / "StatusMotion"
        subprocess.run(["swiftc", "-parse-as-library", source / "StatusReference.swift",
                        "-o", reference], check=True)
        subprocess.run(["swiftc", "-O", "-parse-as-library", source / "ControlRecording.swift",
                        source / "StatusHost.swift", source / "StatusMotion.swift", "-o", driver], check=True)
        for profile in PROFILES:
            raw = root / profile
            subprocess.run([driver, reference, program.resolve(), raw, profile], check=True)
            compact(raw, out / profile)


def check(path):
    report = json.loads((path / "events.json").read_bytes())
    times = np.array(json.loads((path / "times.json").read_bytes()))
    kind = report["kind"]
    before = path.name == "before"
    menu = kind.endswith("menu")
    require(kind == ("glass-menu" if before else path.name), path, "wrong profile")
    require(report["scale"] == 2 and report["item"] == [71, 24] and
            not any(report[k] for k in ("reduceMotion", "reduceTransparency", "increaseContrast")),
            path, "different display or accessibility settings")
    events = {e["action"]: e for e in report["events"]}
    t = {k: e["ms"] for k, e in events.items()}
    order = ["rest", "down", "held", "up", "open"]
    if menu:
        order += ["next", "skip"]
    order += ["escape", "closed", "again", "release", "reopened", "dismiss", "finished"]
    if menu:
        order += ["press", "dragged", "drop", "dropped"]
    if kind == "glass-menu" and not before:
        order += ["miss-armed", "miss-released", "miss-closed", "replace-armed",
                  "Offline", "Scanner", "replace-released", "replace-closed"]
        for test in ("miss", "replace"):
            require(events[test + "-armed"]["selected"] == ["Scan Document"]
                    and events[test + "-released"]["selected"] == []
                    and events[test + "-released"]["visible"] and not events[test + "-closed"]["visible"],
                    path, test, "stale command")
        for device in ("Offline", "Scanner"):
            require(events[device]["visible"] and events[device]["selected"] == [], path, device)
    require(list(t) == order and len(t) == len(report["events"]) and np.all(np.diff(list(t.values())) >= 0)
            and t["up"] - t["down"] >= 300 and 36 <= t["release"] - t["again"] < 170,
            path, "input trace")
    with Image.open(path / "alpha.png") as image:
        require(image.size == (84 * 50, len(times)) and image.mode == "L"
                and np.all(np.diff(times) > 0), path, "frame order or shape")
        frames = np.asarray(image).reshape(-1, 50, 84)
    # Fixed interior crops exclude the shadow, the menubar and transparent corners.
    level = frames[:, 3:20 if menu else 40, 8:34 if menu else 75].mean(axis=(1, 2)) / 255
    for key in ("rest", "held", "open", "closed", "reopened", "finished"):
        visible = key in ("held", "open", "reopened")
        require(events[key]["visible"] is visible and events[key]["commands"] ==
                (COMMANDS if menu and visible else []), path, key, "accessibility")
        if key != "rest":
            frame = np.searchsorted(times, t[key]) - 1
            require(frame >= 0 and abs(level[frame] - int(visible)) < 0.06, path, key, "opacity")
    if menu:
        require(events["skip"]["selected"] == ["Scan Document"], path, "keyboard skip")
        require(events["dragged"]["visible"] and events["dragged"]["commands"] == COMMANDS
                and events["dragged"]["selected"] == ([] if before else ["Scan Document"])
                and events["dropped"]["visible"] is before, path, "drag")
        actions = ["registered\tScanner\tStandard\t0"]
        if not before:
            actions += ["Field record\tScanner\tStandard\t1"]
            actions += [f"device\t{device}\tStandard\t1" for device in ("Offline", "Scanner")]
        require(report["actions"] == (["Scan Document"] if kind.startswith("swiftui") else actions),
                path, "missing or duplicate callback")
    for key in (("open", "skip", "dragged") if menu else ("open",)):
        with Image.open(path / (key + ".png")) as image:
            require(image.size == (336, 200) and image.mode == "RGB" and image.getbbox(),
                    path, key, "missing appearance")
            if menu:
                rgb = np.asarray(image, dtype=int)
                y, x = np.where((rgb[:, :, 2] - rgb[:, :, 0] > 70) & (rgb[:, :, 2] > 160))
                if key == "open" or before and key == "dragged":
                    require(not len(x), path, key, "unexpected selection")
                else:
                    require(len(x) and (x.min(), y.min(), x.max(), y.max()) == (25, 34, 143, 57),
                            path, key, "expected the SwiftUI 119 × 24 pt highlight")
    timings = []
    for start, stop in (("down", "held"), ("again", "reopened"),
                        ("escape", "closed"), ("dismiss", "finished")):
        mask = (times >= t[start]) & (times <= t[stop])
        ms, signal = times[mask] - t[start], level[mask]
        opening = start in ("down", "again")
        if not opening:
            signal = 1 - signal
        middle = np.count_nonzero((signal > .1) & (signal < .9))
        require(np.any(signal >= .9), path, start, "incomplete transition")
        first = ms[signal >= .9][0]
        if opening:
            require(middle >= 3 if before else middle == 0, path, start, "unexpected reveal", middle)
            timings.append(round(first))
        else:
            require(middle >= 3, path, start, "missing exit samples")
            timings.append(round(first - ms[signal >= .1][0]))
    print(path.name, "90% open and reopen, 10–90% exits in ms", timings)
    return timings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, metavar="LIGHTBOX")
    parser.add_argument("output", type=Path, nargs="?")
    args = parser.parse_args()
    if args.capture:
        if not args.output or args.output.exists():
            parser.error("--capture requires a fresh output directory")
        capture(args.capture, args.output)
    directory = args.output or ARCHIVE
    for name in PROFILES:
        check(directory / name)
    if directory.resolve() == ARCHIVE.resolve():
        check(directory / "before")


if __name__ == "__main__":
    main()
