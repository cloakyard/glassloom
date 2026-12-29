"""Select the newest stable Xcode and require the requested iOS 27 simulators in CI."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

PREFERRED = {"iPhone": "iPhone-17", "iPad": "iPad-A16"}


def candidates(apps):
    # Hosted images provide several aliases per bundle. Avoid lexical
    # ordering (27.10 vs 27.9) and aliases to beta builds.
    releases = {}
    for app in apps:
        match = re.fullmatch(r"Xcode_(\d+(?:\.\d+)*)\.app", app.name)
        if not match or re.search(r"beta|alpha|preview", app.resolve().name, re.I):
            continue
        developer = app / "Contents/Developer"
        if developer.is_dir():
            releases[tuple(map(int, match[1].split(".")))] = developer
    return [releases[key] for key in sorted(releases, reverse=True)]


def stable(path, version):
    # GitHub's 20261216 image publishes numeric aliases for the final
    # App Store build 27C47 but retains its Release_Candidate directory.
    # Other candidates need evidence of promotion before we use them.
    bundle = path.resolve().parents[1].name
    if re.search(r"rc|release[ _-]?candidate", bundle, re.I):
        return version.splitlines() == ["Xcode 27.3", "Build version 27C47"]
    return True


def select_xcode(apps):
    active = subprocess.check_output(["xcodebuild", "-version"], text=True).splitlines()[0]
    current = tuple(map(int, active.split()[1].split(".")))
    print(f"Runner default: {active}", file=sys.stderr)
    for path in candidates(apps):
        env = dict(os.environ, DEVELOPER_DIR=str(path))
        try:
            version = subprocess.check_output(["xcodebuild", "-version"], env=env, text=True)
            if not stable(path, version):
                continue
            if tuple(map(int, version.split()[1].split("."))) <= current:
                break
            subprocess.run(["xcrun", "--sdk", "iphonesimulator", "--show-sdk-version"],
                           check=True, env=env, stdout=sys.stderr)
        except subprocess.CalledProcessError:
            continue
        return path
    return None


def select_device(devices, family):
    choices = []
    for runtime, rows in devices.items():
        suffix = runtime.partition(".SimRuntime.iOS-")[2]
        if not re.fullmatch(r"27(-\d+)+", suffix):
            continue
        version = tuple(map(int, suffix.split("-")))
        for row in rows:
            kind = row.get("deviceTypeIdentifier", "").partition(".SimDeviceType.")[2]
            if (not kind.startswith(family + "-") or row.get("state") != "Shutdown"
                    or not row.get("isAvailable", True) or not row.get("udid")):
                continue
            choices.append((version, kind == PREFERRED[family], kind, row["udid"]))
    if not choices:
        raise SystemExit(f"No idle {family} simulator on iOS 27. Cannot run the comparison.")
    version, _, kind, udid = max(choices)
    print(f"{kind} on iOS {'.'.join(map(str, version))}", file=sys.stderr)
    return udid


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--devices", nargs="+", choices=PREFERRED)
    args = parser.parse_args()
    if args.devices:
        devices = json.loads(subprocess.check_output(
            ["xcrun", "simctl", "list", "devices", "available", "--json"]))["devices"]
        for family in args.devices:
            print(f"{family}={select_device(devices, family)}")
    else:
        path = select_xcode(Path("/Applications").glob("Xcode_*.app"))
        if path:
            print(f"DEVELOPER_DIR={path}")
