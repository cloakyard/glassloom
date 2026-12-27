#!/usr/bin/env python3
"""Record stationary SwiftUI glass with five foreground choices on a disposable simulator."""
import argparse
import json
from pathlib import Path
import platform
import plistlib
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = "org.cloakyard.glass.luminance"
FIELDS = ["000000", "404040", "757575", "767676", "808080", "BFBFBF", "FFFFFF", "1264DE", "FFD84D",
          "000000-FFFFFF", "FFFFFF-000000"]


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def sim(*args):
    return run("xcrun", "simctl", *args)


def build(tmp):
    app = Path(tmp) / "Luminance.app"
    app.mkdir()
    sdk = run("xcrun", "--sdk", "iphonesimulator", "--show-sdk-path")
    run("xcrun", "--sdk", "iphonesimulator", "swiftc", "-sdk", sdk, "-parse-as-library",
        "-target", platform.machine() + "-apple-ios26.0-simulator",
        ROOT / "reference/luminance/Luminance.swift", "-o", app / "Luminance")
    info = dict(CFBundleExecutable="Luminance", CFBundleIdentifier=BUNDLE, CFBundleName="Luminance",
                CFBundleVersion="1", CFBundleShortVersionString="1.0", CFBundlePackageType="APPL",
                UIDeviceFamily=[1, 2], MinimumOSVersion="26.0", UILaunchScreen={},
                UIApplicationSceneManifest={"UIApplicationSupportsMultipleScenes": False})
    (app / "Info.plist").write_bytes(plistlib.dumps(info))
    return app


def capture(out, model, runtime, fields):
    out.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="glassloom-luminance-") as tmp:
        app = build(tmp)
        udid = sim("create", "Glassloom luminance", "com.apple.CoreSimulator.SimDeviceType." + model,
                   "com.apple.CoreSimulator.SimRuntime.iOS-" + runtime.replace(".", "-"))
        try:
            print(model, runtime, udid, flush=True)
            sim("bootstatus", udid, "-b")
            sim("install", udid, app)
            landmark = Path(sim("get_app_container", udid, BUNDLE, "data")) / "Documents/study.json"
            for theme in ["light", "dark"]:
                sim("ui", udid, "appearance", theme)
                for field in fields:
                    landmark.unlink(missing_ok=True)
                    sim("launch", "--terminate-running-process", udid, BUNDLE, field)
                    for _ in range(100):
                        if landmark.exists():
                            break
                        time.sleep(.1)
                    state = json.loads(landmark.read_text())
                    if state["backdrop"] != field or any(state[k] for k in ("contrast", "reduceMotion", "reduceTransparency")):
                        raise ValueError(state)
                    state.update(model=model, theme=theme)
                    stem = out / f"{theme}-{field}"
                    stem.with_suffix(".json").write_text(json.dumps(state))
                    time.sleep(1)
                    sim("io", udid, "screenshot", "--type=png", stem.with_suffix(".png"))
                    print(theme, field, state["width"], flush=True)
        finally:
            subprocess.run(["xcrun", "simctl", "shutdown", udid], check=False)
            sim("delete", udid)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=["iPhone-17", "iPad-A16"])
    parser.add_argument("output", type=Path)
    parser.add_argument("--runtime", default="27.3")
    parser.add_argument("--fields", nargs="+", choices=FIELDS, default=FIELDS)
    args = parser.parse_args()
    capture(args.output, args.model, args.runtime, args.fields)


if __name__ == "__main__":
    main()
