"""Run the SwiftUI late release cases twice with each starting value."""
import argparse
from pathlib import Path
import csv
import json
import platform
import subprocess
import sys

import numpy as np

sys.path.insert(0, "scripts")
from switch_recording import rim

# Stay on the same setting for the first gesture. The second gesture
# changes it, so the next pair begins on the opposite side.
TRIALS = r'''
    for run in 1...2 {
        for initial in [false, true] {
            for changes in [false, true] {
                let label = "\(run)-\(initial ? "on" : "off")-\(changes ? "change" : "return")"
                try await phase(label + "-rest", wait: 730)
                try await phase(label + "-press", .leftMouseDown, initial ? 188 : 172, wait: 330)
                let drag: CGFloat = changes ? 176 : 190
                try await phase(label + "-drag", .leftMouseDragged, initial ? 360 - drag : drag, wait: 370)
                try await phase(label + "-release", .leftMouseUp, initial == changes ? 170 : 190, wait: 780)
            }
        }
    }
'''


PRELIFT = r'''
    try await phase("off", wait: 730)
    for initial in [false, true] {
        if initial {
            try await phase("set-down", .leftMouseDown, 172, wait: 70)
            try await phase("set-on", .leftMouseUp, 172, wait: 780)
        }
        for delay in [-1, 0, 8, 16, 40, 100] {
            let label = "\(initial ? "on" : "off")-\(delay < 0 ? "up" : String(delay))"
            let home: CGFloat = initial ? 190 : 170
            try await phase(label + "-press", .leftMouseDown, initial ? 188 : 172, wait: 330)
            try await phase(label + "-drag", .leftMouseDragged, 360 - home, wait: 370)
            let move = elapsed()
            if delay >= 0 { recording.mouse(.leftMouseDragged, home, 170) }
            if delay > 0 {
                try await Task.sleep(for: .milliseconds(delay), tolerance: .microseconds(100))
            }
            let up = elapsed()
            recording.mouse(.leftMouseUp, home, 170)
            try await Task.sleep(for: .milliseconds(780))
            let value = await command(0), changes = await command(5)
            events.append(["name":label + "-release", "ms":move, "up":up, "end":elapsed(),
                           "value":value, "changes":changes])
        }
    }
'''


def capture(root, trials):
    root.mkdir(parents=True)
    ref = Path("reference/interaction")
    original = (ref / "SwitchReplay.swift").read_text()
    start = original.index('    if ProcessInfo.processInfo.environment["GLASS_SWITCH_INTERRUPTS"] == "settle"')
    end = original.index('    try await stream.stopCapture()', start)
    source = root / "SwitchReplay.swift"
    source.write_text(original[:start] + trials + original[end:])
    binary = root / "native"
    subprocess.run(["xcrun", "swiftc", ref / "ControlRecording.swift", source, ref / "SwitchReference.swift",
                    "-target", f"{platform.machine()}-apple-macos26.0", "-o", binary], check=True)
    for theme in ("light", "dark"):
        folder = root / theme
        folder.mkdir()
        subprocess.run([binary, folder, theme], check=True)


def read(folder, theme):
    info = json.loads((folder / "timeline.json").read_text())
    assert info["dark"] == (theme == "dark") and info["key"] and info["scale"] == 2
    assert not any(info[key] for key in ("reduceMotion", "reduceTransparency", "increaseContrast"))
    times = np.asarray(info["frames_ms"])
    assert np.all(np.diff(times) > 0)
    frames = np.memmap(folder / "frames.bgra", dtype=np.uint8, mode="r").reshape(len(times), 104, 160, 4)
    return info["events"], times, frames


def samples(times, frames, up):
    delta = times - up
    for ms in (0, 8, 16, 24, 32, 40, 50, 60, 70, 80, 90):
        idx = np.searchsorted(delta, ms, side="right") - 1
        assert idx >= 0
        center, span = rim(frames[idx, :, :, 2::-1])
        yield ms, round(delta[idx], 3), center, span


def measure(root, out, prelift=False):
    rows = csv.writer(out, lineterminator="\n")
    group = ["initial", "request_ms", "move_to_up_ms"] if prelift else ["run", "initial", "action"]
    rows.writerow(["appearance", *group, "sample_ms", "frame_ms", "center_pt", "span_pt", "end_value"])
    for theme in ("light", "dark"):
        events, times, frames = read(root / theme, theme)
        if prelift:
            releases = [ev for ev in events if ev["name"].endswith("-release")]
            assert len(releases) == 12
            for ev in releases:
                initial, delay, _ = ev["name"].split("-")
                assert ev["value"] == ev["changes"] == (initial == "on")
                gap = "" if delay == "up" else round(ev["up"] - ev["ms"], 3)
                for sample in samples(times, frames, ev["up"]):
                    rows.writerow([theme, initial, delay, gap, *sample, ev["value"]])
            continue
        assert len(events) == 32
        changes = 0
        for i in range(0, len(events), 4):
            rest, press, drag, release = events[i:i + 4]
            run, initial, action, phase = release["name"].split("-")
            assert phase == "release"
            active = initial == "on"
            for event in (rest, press, drag):
                assert event["value"] == active and event["changes"] == changes, event
            changes += int(action == "change")
            assert release["value"] == (active != (action == "change")) and release["changes"] == changes
            for sample in samples(times, frames, release["ms"]):
                rows.writerow([theme, run, initial, action, *sample, release["value"]])


def paired(root, out):
    rows = csv.writer(out, lineterminator="\n")
    rows.writerow(["appearance", "case", "sample_ms", "swiftui_frame_ms", "gpui_frame_ms",
                   "swiftui_center_pt", "gpui_center_pt", "swiftui_span_pt", "gpui_span_pt",
                   "swiftui_end_value", "gpui_end_value"])
    for theme in ("light", "dark"):
        fixtures = [read(root / theme / app, theme) for app in ("swiftui", "gpui")]
        for case in ("late-left-release", "late-right-release"):
            runs = []
            for events, times, frames in fixtures:
                event = next(ev for ev in events if ev["name"] == case)
                runs.append([(*sample, event["value"]) for sample in samples(times, frames, event["ms"])])
            for a, b in zip(*runs, strict=True):
                assert a[0] == b[0]
                rows.writerow([theme, case, a[0], *[x for pair in zip(a[1:], b[1:]) for x in pair]])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--prelift", action="store_true", help="send a return move just before release")
    mode.add_argument("--paired", action="store_true", help="read an existing lifecycle replay to stdout")
    args = parser.parse_args()
    root = args.directory.resolve()
    if args.paired:
        paired(root, sys.stdout)
    else:
        capture(root, PRELIFT if args.prelift else TRIALS)
        with (root / ("prelift.csv" if args.prelift else "mirrored.csv")).open("w") as out:
            measure(root, out, args.prelift)
