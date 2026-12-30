"""Run the SwiftUI late release cases twice with each starting value."""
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


def capture(root):
    root.mkdir(parents=True)
    ref = Path("reference/interaction")
    original = (ref / "SwitchReplay.swift").read_text()
    start = original.index('    if ProcessInfo.processInfo.environment["GLASS_SWITCH_INTERRUPTS"] == "settle"')
    end = original.index('    try await stream.stopCapture()', start)
    source = root / "SwitchReplay.swift"
    source.write_text(original[:start] + TRIALS + original[end:])
    binary = root / "native"
    subprocess.run(["xcrun", "swiftc", ref / "ControlRecording.swift", source, ref / "SwitchReference.swift",
                    "-target", f"{platform.machine()}-apple-macos26.0", "-o", binary], check=True)
    for theme in ("light", "dark"):
        folder = root / theme
        folder.mkdir()
        subprocess.run([binary, folder, theme], check=True)


def measure(root, out):
    rows = csv.writer(out, lineterminator="\n")
    rows.writerow(["appearance", "run", "initial", "action", "sample_ms", "frame_ms", "center_pt", "span_pt", "end_value"])
    for theme in ("light", "dark"):
        folder = root / theme
        info = json.loads((folder / "timeline.json").read_text())
        assert info["dark"] == (theme == "dark") and info["key"] and info["scale"] == 2
        assert not any(info[key] for key in ("reduceMotion", "reduceTransparency", "increaseContrast"))
        times = np.asarray(info["frames_ms"])
        assert np.all(np.diff(times) > 0)
        frames = np.memmap(folder / "frames.bgra", dtype=np.uint8, mode="r").reshape(len(times), 104, 160, 4)
        events = info["events"]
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
            delta = times - release["ms"]
            for ms in (0, 8, 16, 24, 32, 40, 50, 60, 70, 80, 90):
                idx = np.searchsorted(delta, ms, side="right") - 1
                assert idx >= 0
                center, span = rim(frames[idx, :, :, 2::-1])
                rows.writerow([theme, run, initial, action, ms, round(delta[idx], 3), center, span, release["value"]])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python3 mirror.py NEW_WORK_DIRECTORY")
    root = Path(sys.argv[1]).resolve()
    capture(root)
    with (root / "mirrored.csv").open("w") as out:
        measure(root, out)
