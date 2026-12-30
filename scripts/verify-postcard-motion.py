#!/usr/bin/env python3
"""Measure the macOS Postcard review from displayed pixels and cancellation receipts."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/verification/postcard-preview/motion"


def require(condition, context):
    if not condition:
        raise ValueError(context)


def capture(program):
    native = ROOT / "reference/interaction"
    with tempfile.TemporaryDirectory() as scratch:
        folder = Path(scratch)
        probe, run = folder / "probe", folder / "capture"
        subprocess.run(["swiftc", "-O", "-parse-as-library", native / "ControlRecording.swift",
                        native / "PostcardMotion.swift", "-o", probe], check=True)
        subprocess.run([probe, program.resolve(), run], check=True)
        report = json.loads((run / "report.json").read_bytes())
        report["host"] = subprocess.check_output(["sw_vers"], text=True).splitlines()
        report["sdk"] = subprocess.check_output(["xcodebuild", "-version"], text=True).splitlines()
        report["binary"] = hashlib.sha256(program.read_bytes()).hexdigest()
        report["receipts"] = (run / "actions.tsv").read_text().splitlines()
        report["times"] = [round(t, 3) for t in report["times"]]
        for event in report["events"]:
            event["ms"] = round(event["ms"], 3)
        # One column per complete ScreenCaptureKit frame. Keep every vertical
        # pixel, averaging the 12 pt stripe horizontally before discarding BGRA.
        raw = np.fromfile(run / "frames.bgra", dtype=np.uint8).reshape(-1, 960, 24, 4)
        columns = raw[:, :, :, 2::-1].mean(axis=2).astype(np.uint8)
        return report, columns.transpose(1, 0, 2)


def verify(report, columns):
    require(not any(report[k] for k in ("reduceMotion", "reduceTransparency", "increaseContrast")),
            "Expected standard motion and transparency")
    require(report["host"] and report["sdk"] and len(bytes.fromhex(report["binary"])) == 32,
            "Missing host or executable identity")
    require(report["receipts"] == ["0\tCancelled\t"] * 3, "Expected exactly three cancellations")
    events = report["events"]
    require([e["action"] for e in events] == [
        "open", "escape", "restored", "reverse", "escape", "repeat", "restored",
        "reopen", "escape", "restored"], "Incorrect keyboard or focus sequence")
    require([e["receipts"] for e in events if e["action"] == "restored"] == [1, 2, 3],
            "Wrong cancellation count at focus restoration")
    stamps = [e["ms"] for e in events]
    times = np.asarray(report["times"])
    require(np.all(np.diff(stamps) > 0) and np.all(np.diff(times) > 0), "Nonmonotone timestamps")
    require(95 < stamps[4] - stamps[3] < 230 and 25 < stamps[5] - stamps[4] < 160,
            "Expected an early Escape and a second Escape while closing")
    require(columns.shape == (960, len(times), 3), "Missing frame samples")
    rgb = columns.astype(np.int16)
    # Find the warm top of the preview in the bottom 205 pt. The unobscured
    # illustration above this area uses the same artwork, hence the crop.
    mask = (rgb[550:, :, 0] > 190) & (rgb[550:, :, 0] - rgb[550:, :, 2] > 43)
    travel = np.where(mask.any(axis=0), 205 - mask.argmax(axis=0) / 2, 0)
    # The fixed, light area under the toolbar darkens from red 242 to 156.
    shade = 242 - rgb[95, :, 0]
    result = {}
    for start, end in [(0, 2), (3, 6), (7, 9)]:
        name = events[start]["action"]
        inside = (times >= stamps[start]) & (times < stamps[end])
        t, y, dim = times[inside], travel[inside], shade[inside]
        require(len(y) >= 12 and y[0] == y[-1] == 0 and abs(dim[0]) <= 2 and abs(dim[-1]) <= 2,
                f"{name} did not return to rest")
        for path, tolerance in [(y, 1), (dim, 2)]:
            turn = path.argmax()
            require(len(np.unique(path[:turn+1])) >= 5 and len(np.unique(path[turn:])) >= 5,
                    f"{name} missing intermediate positions or backdrop levels")
            require(np.all(np.diff(path[:turn+1]) >= -tolerance)
                    and np.all(np.diff(path[turn:]) <= tolerance), f"{name} reversed direction twice")
        pivot = y.argmax()
        rising = len(np.unique(y[:pivot+1])) - 2
        falling = len(np.unique(y[pivot:])) - 2
        if name == "reverse":
            require(10 <= y.max() < 133 and 15 < dim.max() < 80, "Early Escape reached an endpoint")
            require(y[t < stamps[start+1]].max() > 0, "No visible movement before interruption")
        else:
            require(144 <= y.max() <= 146 and 84 <= dim.max() <= 88, f"{name} missed full extent")
            require(y[t < stamps[start+1]][-1] == y.max(), f"{name} did not hold at full extent")
        result[name] = dict(intermediateUp=rising, intermediateDown=falling,
                            highestEdgePt=480 - float(y.max()), peakRedDrop=int(dim.max()))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, metavar="POSTCARD")
    parser.add_argument("folder", type=Path, nargs="?", default=ARCHIVE)
    args = parser.parse_args()
    if args.capture:
        if args.folder.exists():
            parser.error("Use a fresh output directory")
        data, strip = capture(args.capture)
        verify(data, strip)
        args.folder.mkdir(parents=True)
        (args.folder / "report.json").write_text(json.dumps(data, indent=2) + "\n")
        Image.fromarray(strip).save(args.folder / "columns.png")
    folders = [args.folder]
    if args.folder.resolve() == ARCHIVE.resolve():
        folders.append(args.folder / "repeat")
    identities = set()
    for folder in folders:
        saved = json.loads((folder / "report.json").read_bytes())
        identities.add(saved["binary"])
        with Image.open(folder / "columns.png") as image:
            print(folder.name, json.dumps(verify(saved, np.asarray(image)), indent=2))
    require(len(identities) == 1, "Expected repeat from the same executable")
