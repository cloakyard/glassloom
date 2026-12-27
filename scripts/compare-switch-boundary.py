#!/usr/bin/env python3
"""Run or summarize the isolated six-drag SwiftUI switch study on OS 27.3."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
TEST = ROOT / "evidence/macos/inspection/handoff/boundary/TouchTests.swift"
DEVICES = {"iPhone-17": ("iOS", "iPhone18,3"), "iPad-A16": ("iPadOS", "iPad15,7")}


def sim(*args):
    return subprocess.check_output(["xcrun", "simctl", *args], text=True).strip()


def capture(root, kind):
    folder = root / kind
    folder.mkdir(parents=True)
    source = ROOT / "reference/interaction"
    for file in (source / "Controls.swift", source / "TouchApp.swift", source / "project.yml", TEST):
        shutil.copyfile(file, folder / file.name)
    device = sim("create", f"Glass switch boundary {kind}", "com.apple.CoreSimulator.SimDeviceType." + kind,
                 "com.apple.CoreSimulator.SimRuntime.iOS-27-3")
    try:
        sim("boot", device)
        (folder / "boot.log").write_text(sim("bootstatus", device, "-b"))
        options = ["-scheme", "TouchFixture", "-destination", f"id={device}", "-derivedDataPath", "build"]
        for log, command in [
            ("generate", ["xcodegen", "generate"]),
            ("build", ["xcodebuild", "-quiet", "build-for-testing", *options]),
            ("study", ["xcodebuild", "test-without-building", *options,
                       "-only-testing:TouchTests/TouchTests/testSwitchBoundary",
                       "-parallel-testing-enabled", "NO", "-resultBundlePath", "study.xcresult"]),
        ]:
            with (folder / f"{log}.log").open("w") as stream:
                subprocess.run(command, cwd=folder, stdout=stream, stderr=subprocess.STDOUT, check=True)
        files = Path(sim("get_app_container", device, "org.cloakyard.glass.touchfixture", "data")) / "Documents"
        raw = folder / "raw"
        raw.mkdir()
        for file in [files / "conditions.json", *files.glob("gesture-*.json")]:
            shutil.copyfile(file, raw / file.name)
    finally:
        subprocess.run(["xcrun", "simctl", "shutdown", device])
        sim("delete", device)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def summarize(folder):
    log = (folder / "study.log").read_text()
    require("TEST EXECUTE SUCCEEDED" in log and "testSwitchBoundary]' passed" in log, "failed XCTest")
    calls = [list(map(int, row)) for row in re.findall(r"BOUNDARY (\d+) (-?\d+) ([01]) ([01])", log)]
    require([row[1] for row in calls] == [9, -9, 10, -10, 8, -8], "unexpected stroke order")
    raw = folder / "raw"
    c = json.loads((raw / "conditions.json").read_bytes())
    require((c["platform"], c["device"]) == DEVICES[folder.name] and c["os"].startswith("Version 27.3 ")
            and c["backdrop"] == "light" and c["fixture"] == "controls" and c["width"] < c["height"]
            and not any(c[k] for k in ("increaseContrast", "reduceTransparency", "reduceMotion")),
            "unexpected study conditions")
    paths = {i: (dx, bool(initial), bool(final)) for i, dx, initial, final in calls}
    require(len(paths) == 6 and max(paths) == len(list(raw.glob("gesture-*.json"))), "missing contacts")
    prior, gestures = False, []
    for i in range(1, max(paths) + 1):
        points = json.loads((raw / f"gesture-{i}.json").read_bytes())
        down, up = points[0], points[-1]
        probe = up["afterRelease"]
        require(down["phase"] == "down" and up["phase"] == "up"
                and all(p["phase"] == "move" for p in points[1:-1]) and probe["elapsed"] >= .1,
                f"invalid gesture {i}")
        delivered = [p for p in points if "bindings" in p]
        values = [p["bindings"]["alerts"] for p in delivered]
        end = probe["bindings"]["alerts"]
        require(values[0] is prior and type(end) is bool, f"discontinuous switch state at {i}")
        x = [round(p["x"] - c["width"] / 2, 3) for p in points]
        actual = round(x[-1] - x[0], 3)
        dx, initial, final = paths.get(i, (0, prior, not prior))
        require(initial is prior and final is end and abs(actual - dx) <= 1, f"unexpected result at {i}")
        if dx:
            require(len(delivered) > 2 and initial == (dx < 0) and abs(x[0] - (12 if initial else -12)) <= 1,
                    f"invalid grip at {i}")
        gestures.append(dict(gesture=i, input="drag" if dx else "reset", requestedDxPt=dx, actualDxPt=actual,
                             startXPt=x[0], endXPt=x[-1], rangeXPt=[min(x), max(x)], moves=len(delivered)-2,
                             firstMoveMs=round(points[1]["seconds"]*1000, 3) if dx else None,
                             lastMoveToLiftMs=round((up["seconds"] - points[-2]["seconds"])*1000, 3) if dx else None,
                             coalesced=len(points)-len(delivered), down=prior, changedInMoves=any(
                                 v is not prior for v in values[1:-1]), up=values[-1],
                             followUpMs=round(probe["elapsed"]*1000, 3), followUp=end,
                             accessibility=final if dx else None))
        prior = end
    return dict(conditions=c, gestures=gestures)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="new capture folder or an earlier raw run")
    parser.add_argument("--capture", action="store_true", help="create temporary iPhone and iPad simulators")
    args = parser.parse_args()
    if args.capture:
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda kind: capture(args.root, kind), DEVICES))
    runs = {kind: summarize(args.root / kind) for kind in DEVICES}
    print(json.dumps(dict(schema=1, runs=runs), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
