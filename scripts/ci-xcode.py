"""Select the newest installed stable Xcode for SwiftUI CI without changing the host."""
import os
from pathlib import Path
import re
import subprocess
import sys


def candidates(apps):
    # Hosted images provide several aliases per bundle. Avoid lexical
    # ordering (26.10 vs 26.9) and aliases to beta or RC builds.
    releases = {}
    for app in apps:
        match = re.fullmatch(r"Xcode_(\d+(?:\.\d+)*)\.app", app.name)
        if not match or re.search(r"beta|alpha|preview|rc", app.resolve().name, re.I):
            continue
        developer = app / "Contents/Developer"
        if developer.is_dir():
            releases[tuple(map(int, match[1].split(".")))] = developer
    return [releases[key] for key in sorted(releases, reverse=True)]


if __name__ == "__main__":
    active = subprocess.check_output(["xcodebuild", "-version"], text=True).splitlines()[0]
    current = tuple(map(int, active.split()[1].split(".")))
    print(f"Runner default: {active}", file=sys.stderr)
    for path in candidates(Path("/Applications").glob("Xcode_*.app")):
        env = dict(os.environ, DEVELOPER_DIR=str(path))
        try:
            version = subprocess.check_output(["xcodebuild", "-version"], env=env, text=True)
            if tuple(map(int, version.split()[1].split("."))) <= current:
                break
            subprocess.run(["xcrun", "--sdk", "iphonesimulator", "--show-sdk-version"],
                           check=True, env=env, stdout=sys.stderr)
        except subprocess.CalledProcessError:
            continue
        print(f"DEVELOPER_DIR={path}")
        break
