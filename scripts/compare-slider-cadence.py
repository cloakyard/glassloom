#!/usr/bin/env python3
"""Capture and audit isolated SwiftUI slider dispatch, setter and display-link readings."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import runpy
import shutil
from statistics import median
import subprocess

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "evidence/macos/inspection/cadence"
SOURCE = ROOT / "reference/interaction"
DEVICES = {"iPhone-17": ("iPhone", "iOS"), "iPad-A16": ("iPad", "iPadOS")}


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"fixture changed at {old}")
    return text.replace(old, new)


def stage(folder):
    # Instrument only the disposable copy. Keep the existing control and probes.
    shutil.copyfile(SOURCE / "project.yml", folder / "project.yml")
    shutil.copyfile(FIXTURE / "TouchTests.swift", folder / "TouchTests.swift")
    controls = (SOURCE / "Controls.swift").read_text()
    controls = replace(controls, "@Published var value = 0.25", """var observe: ((Double, Bool) -> Void)?
    @Published var value = 0.25 { didSet { observe?(value, sliderEditing) } }""")
    controls = replace(controls, "var sliderEditing = false", "var sliderEditing = false { didSet { observe?(value, sliderEditing) } }")
    (folder / "Controls.swift").write_text(controls)
    app = (SOURCE / "TouchApp.swift").read_text()
    app = replace(app, "fileprivate weak var sliderStudy: InteractionModel?", """private var writes = [SliderReading]()
    fileprivate weak var sliderStudy: InteractionModel? {
        didSet {
            sliderStudy?.observe = { [weak self] value, editing in
                guard let self else { return }
                self.writes.append(SliderReading(seconds: ProcessInfo.processInfo.systemUptime - self.down,
                                                 value: value, editing: editing))
            }
        }
    }""")
    app = replace(app, "var sliderFrames: [SliderReading]?", """var sliderFrames: [SliderReading]?
        var writes: [SliderReading]?
        var releaseStart: TimeInterval?""")
    app = replace(app, "sliderUntil = .infinity", "writes.removeAll(keepingCapacity: true)\n                sliderUntil = .infinity")
    app = replace(app, "sliderUntil = delivered + 0.1", "sliderUntil = delivered + 0.55")
    app = replace(app, "result[last].sliderFrames = self.sliderFrames", """result[last].sliderFrames = self.sliderFrames
                    result[last].writes = self.writes
                    result[last].releaseStart = released - start""")
    prefix = 'ProcessInfo.processInfo.environment["GLASS_CADENCE_RUN"]! + "-" + '
    for name in ("gesture-", "conditions.json"):
        old = 'appendingPathComponent("' + name
        app = replace(app, old, 'appendingPathComponent(' + prefix + '"' + name)
    (folder / "TouchApp.swift").write_text(app)


def sim(*args):
    return subprocess.check_output(["xcrun", "simctl", *args], text=True).strip()


def run(folder, device):
    options = ["-scheme", "TouchFixture", "-destination", f"id={device}", "-derivedDataPath", "build"]
    for log, cmd in [
        ("generate", ["xcodegen", "generate"]),
        ("build", ["xcodebuild", "-quiet", "build-for-testing", *options]),
        ("study", ["xcodebuild", "test-without-building", *options, "-parallel-testing-enabled", "NO",
                   "-only-testing:TouchTests/TouchTests/testSliderCadence", "-resultBundlePath", "study.xcresult"]),
    ]:
        with (folder / f"{log}.log").open("w") as stream:
            subprocess.run(cmd, cwd=folder, stdout=stream, stderr=subprocess.STDOUT, check=True)
    files = Path(sim("get_app_container", device, "org.cloakyard.glass.touchfixture", "data")) / "Documents"
    raw = folder / "raw"
    raw.mkdir()
    for file in files.glob("*.json"):
        shutil.copyfile(file, raw / file.name)


def capture(root, kind):
    folder = root / kind
    folder.mkdir(parents=True)
    stage(folder)
    device = sim("create", f"Glass slider cadence {kind}", "com.apple.CoreSimulator.SimDeviceType." + kind,
                 "com.apple.CoreSimulator.SimRuntime.iOS-27-3")
    try:
        sim("boot", device)
        (folder / "boot.log").write_text(sim("bootstatus", device, "-b"))
        run(folder, device)
    finally:
        subprocess.run(["xcrun", "simctl", "shutdown", device])
        sim("delete", device)


handoff = runpy.run_path(str(Path(__file__).with_name("summary-slider-handoff.py")))
require = handoff["require"]
reading = handoff["reading"]
base = handoff["base"]


def stroke(path, name, speed):
    raw = json.loads(path.read_bytes())
    require(raw[0]["phase"] == "down" and raw[-1]["phase"] == "up"
            and all(p["phase"] == "move" for p in raw[1:-1]), name)
    result = base["stroke"](path, name, speed)
    before, extra = [], []
    count = 0
    for point in raw:
        count += 1
        require(("beforeDispatch" in point) == ("delivered" in point), name)
        if "delivered" in point:
            before.append([*reading(point["beforeDispatch"]), count])
            count = 0
        else:
            extra.append([len(before), base["ms"](point["seconds"]), point["x"], point["y"]])
    up = raw[-1]
    frames = [reading(p) for p in up["sliderFrames"] if p["seconds"] >= up["delivered"] - .12]
    # Retain the handoff study's 100 ms window for direct replay compatibility.
    stop = next(i for i, frame in enumerate(frames) if frame[0] >= result["contacts"][-1][1] + 100)
    result.update(beforeDispatch=before, coalesced=extra, frames=frames[:stop + 1],
                  settlingFrames=frames[stop + 1:], writes=[reading(p) for p in up["writes"]],
                  releaseStartMs=base["ms"](up["releaseStart"]))
    return result


def trial(root, number):
    runs = []
    for kind, (family, platform) in DEVICES.items():
        folder = root / kind
        log = (folder / "study.log").read_text()
        require("TEST EXECUTE SUCCEEDED" in log and "testSliderCadence]' passed" in log, kind)
        for mode in ("light", "dark"):
            prefix = f"{number}-{mode}"
            require(f"CADENCE {prefix}" in log, prefix)
            raw = folder / "raw"
            c = json.loads((raw / f"{prefix}-conditions.json").read_bytes())
            require(c["fixture"] == "controls" and c["releaseProbe"] and c["platform"] == platform, prefix)
            strokes = [stroke(raw / f"{prefix}-gesture-{i}.json", name, 120 if i <= 2 else 320)
                       for i, name in enumerate(handoff["STROKES"], 1)]
            runs.append(dict(family=family, appearance=mode, conditions=c, strokes=strokes))
    doc = dict(schema=1, fixture="SwiftUI slider cadence", trial=number, railPt=252,
               **handoff["COLUMNS"], runs=runs)
    doc["summary"] = handoff["verify"](doc)
    return doc


def measurements(s):
    events = s["contacts"]
    move, up = events[-2:]
    start = s["releaseStartMs"]
    frames = s["frames"] + s["settlingFrames"]
    writes = s["writes"]
    for rows in (frames, writes):
        require(all(a[0] <= b[0] for a, b in zip(rows, rows[1:]))
                and all(0 <= value <= 1 and type(edit) is bool for _, value, edit in rows), s["name"])
    require(start >= up[1] and frames[-1][0] >= up[1] + 550 - .001, "short recording")

    def at(time):
        return next(row[1:] for row in reversed(writes) if row[0] <= time)

    for key in ("after100", "after600"):
        sample = s[key]
        require(at(start + sample[0]) == sample[1:], "poll disagrees with setter")
    require(at(up[1]) == up[4:], "lift disagrees with setter")
    changes = [b for a, b in zip(writes, writes[1:]) if a[1] != b[1]]
    after = [r for r in changes if r[0] > up[1]]
    sign = 1 if s["name"].endswith("forward") else -1
    peak = max(after, key=lambda row: sign * row[1])
    first_frame = next(t for t, v, _ in frames if t > up[1] and v != up[4])
    edited = next(t for t, _, edit in writes if t > up[1] and not edit)
    left, right = s["editingEndWindowMs"]
    require(start + left <= edited <= start + right, "edit transition outside polling bracket")
    return dict(firstMoveToPickupMs=changes[0][0] - events[1][1],
                finalMoveToNextWriteMs=next(t for t, _, _ in changes if t > move[1]) - move[1],
                finalMoveToUpMs=s["beforeDispatch"][-1][0] - move[1],
                upToFirstWriteMs=after[0][0] - up[1], upToFirstCallbackChangeMs=first_frame - up[1],
                writeToCallbackMs=first_frame - after[0][0], upToPeakMs=peak[0] - up[1],
                peakPt=sign * (peak[1] - up[4]) * 252,
                landingPt=sign * (s["after600"][1] - up[4]) * 252,
                upToLastWriteMs=after[-1][0] - up[1], upToEditEndMs=edited - up[1],
                probeMs=s["after100"][0],
                probeSlipPt=abs(s["after100"][1] - at(start + 100)[0]) * 252)


def summarize(docs):
    require([d["trial"] for d in docs] == [1, 2, 3, 4], "expected four trials")
    groups = {}
    gaps = []
    callback_count = write_count = 0
    for doc in docs:
        require(handoff["verify"](doc) == doc["summary"], "bad handoff summary")
        for run in doc["runs"]:
            for s in run["strokes"]:
                key = str(s["requestedPtPerSecond"])
                groups.setdefault(key, []).append(measurements(s))
                frames = s["frames"] + s["settlingFrames"]
                callback_count += len(frames)
                write_count += len(s["writes"])
                up = s["contacts"][-1][1]
                for a, b in zip(frames, frames[1:]):
                    if b[0] - a[0] >= 100:
                        gaps.append(dict(trial=doc["trial"], family=run["family"],
                                         appearance=run["appearance"], name=s["name"],
                                         intervalFromUpMs=[round(t - up, 4) for t in (a[0], b[0])],
                                         probeMs=s["after100"][0]))
    def stats(values):
        return [round(x, 4) for x in (min(values), median(values), max(values))]
    return dict(columns=["minimum", "median", "maximum"],
                allCallbacks=callback_count, setters=write_count, callbackGapsAtLeast100Ms=gaps,
                handoffWindowCounts={k: sum(d["summary"][k] for d in docs) for k in docs[0]["summary"]},
                byRequestedSpeed={k: dict(strokes=len(rows), **{
                    field: stats([r[field] for r in rows]) for field in rows[0]})
                    for k, rows in groups.items()})


def encode(data):
    return json.dumps(data, separators=(",", ":"), allow_nan=False).encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="raw run directory or saved traces.json.gz")
    parser.add_argument("--capture", action="store_true", help="capture using two disposable simulators")
    parser.add_argument("--archive", type=Path, help="write a compressed receipt")
    parser.add_argument("--export", type=Path, help="expand one replayable JSON file per trial")
    args = parser.parse_args()
    if args.capture:
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda kind: capture(args.source, kind), DEVICES))
    if args.source.is_file():
        docs = json.loads(gzip.decompress(args.source.read_bytes()))
    else:
        docs = [trial(args.source, i) for i in range(1, 5)]
    report = summarize(docs)
    if args.archive:
        args.archive.write_bytes(gzip.compress(encode(docs), mtime=0))
    if args.export:
        args.export.mkdir(parents=True, exist_ok=True)
        for d in docs:
            (args.export / f'trial-{d["trial"]}.json').write_bytes(encode(d))
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
