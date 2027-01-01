"""Check direct development dependencies, including releases beyond semver ranges.

Uses only the development Cargo locks. Patched path dependencies have their own
upstream GPUI replay. Compatible transitive updates are resolved by CI separately.
"""
import argparse
import concurrent.futures
import json
import platform
import re
import runpy
import subprocess
import sys
import tomllib
from pathlib import Path

from container_pins import DIGEST, DOCKERFILES, container_pins
from shaders import NAGA_VERSION

ROOT = Path(__file__).resolve().parents[1]
CARGO_ROOTS = {
    "Cargo.lock": {"glassloom", "glassloom-probe"},
    "ports/linux/Cargo.lock": {"glassloom"},
    "ports/windows/Cargo.lock": {"glassloom-d3d-probe"},
    "ports/windows/postcard-receiver/Cargo.lock": {"postcard-receiver"},
}


def fetch(url):
    return subprocess.check_output(["curl", "-fsSL", "--retry", "2", "--max-time", "45", url])


def stable_crate(name):
    prefix = str(len(name)) if len(name) < 3 else (
        f"3/{name[0]}" if len(name) == 3 else f"{name[:2]}/{name[2:4]}")
    records = fetch(f"https://index.crates.io/{prefix}/{name}").splitlines()
    versions = [row["vers"] for row in map(json.loads, records)
                if not row["yanked"] and "-" not in row["vers"].partition("+")[0]]
    return max(versions, key=lambda v: tuple(map(int, v.partition("+")[0].split("."))))


def direct_crates(lock):
    packages = tomllib.loads((ROOT / lock).read_text())["package"]
    registry = {p["name"]: p["version"] for p in packages
                if p.get("source", "").startswith("registry+")}
    roots = CARGO_ROOTS[lock]
    missing = roots.difference(p["name"] for p in packages if "source" not in p)
    if missing:
        raise ValueError(f"{lock} missing local package {', '.join(sorted(missing))}")
    for package in packages:
        if package["name"] in roots and "source" not in package:
            for dep in package["dependencies"]:
                name, *version = dep.split()
                if name in registry:
                    # Cargo includes the version when two copies resolve.
                    yield name, version[0] if version else registry[name]


def gpui_versions():
    # The desktop renderer carries patches. Report its base separately from
    # registry dependencies, which can move through an ordinary cargo update.
    packages = tomllib.loads((ROOT / "Cargo.lock").read_text())["package"]
    base, = (p["version"] for p in packages if p["name"] == "gpui" and "source" not in p)
    return base, stable_crate("gpui")


def check():
    for dockerfile in DOCKERFILES:
        yield from container_pins(dockerfile, (ROOT / dockerfile).read_text())
    for lock in CARGO_ROOTS:
        for name, version in direct_crates(lock):
            yield "crate", name, version, lock
    yield "crate", "naga-cli", NAGA_VERSION, "scripts/shaders.py"
    launch = "examples/web-launch/package.json"
    for name, version in json.loads((ROOT / launch).read_text())["devDependencies"].items():
        yield "npm", name, version, launch
    for path in ("site/package.json", "scripts/webgpu/package.json"):
        manifest = json.loads((ROOT / path).read_text())
        for group in ("dependencies", "devDependencies"):
            for name, version in manifest.get(group, {}).items():
                yield "npm", name, version, path
        for overrides in manifest.get("overrides", {}).values():
            for name, version in overrides.items():
                yield "npm", name, version, path
        if "packageManager" in manifest:
            name, version = manifest["packageManager"].split("@")
            yield "npm", name, version, path
    # The cache action has separate restore and save entry points on one release.
    action = r"uses:\s+(actions/[\w-]+)(?:/[\w-]+)*@([\w.-]+)"
    for workflow in (ROOT / ".github").rglob("*.yml"):
        for name, sha in re.findall(action, workflow.read_text()):
            yield "action", name, sha, str(workflow.relative_to(ROOT))
    path = "ports/windows/requirements.txt"
    for name, version in re.findall(r"^([\w-]+)==(\S+)", (ROOT / path).read_text(), re.M):
        yield "pip", name, version, path
    yield "node", "Node LTS", (ROOT / "site/.node-version").read_text().strip(), "site/.node-version"


def host_tools():
    """Only query locally selected tools. Do not install or switch toolchains."""
    yield "host", "Python", platform.python_version(), sys.executable
    commands = [("rustup", ["rustup", "--version"])]
    if sys.platform == "darwin":
        commands.extend([("Xcode", ["xcodebuild", "-version"]),
                         ("XcodeGen", ["xcodegen", "--version"])])
    for name, command in commands:
        output = subprocess.check_output(command, text=True, timeout=30)
        # rustup adds a build hash and date. Preserve release suffixes on
        # the other tools so a beta with the same number won't match.
        version = output.splitlines()[0].partition(" ")[2].strip()
        if name == "rustup":
            version = version.partition(" (")[0]
        yield "host", name, version, command[0]


def latest_host(name):
    if name == "Python":
        records = json.loads(fetch(
            "https://www.python.org/api/v2/downloads/release/?is_published=true&pre_release=false"))
        # The Python install manager and Python 2 also have 'latest' entries.
        releases = [item["name"].removeprefix("Python ") for item in records
                    if item["is_published"] and item["is_latest"] and not item["pre_release"]
                    and re.fullmatch(r"Python 3\.\d+\.\d+", item["name"])]
        if len(releases) != 1:
            raise ValueError("Expected one latest stable Python 3 release")
        return releases[0]
    if name == "rustup":
        return tomllib.loads(fetch("https://static.rust-lang.org/rustup/release-stable.toml").decode())["version"]
    if name == "Xcode":
        app, = json.loads(fetch("https://itunes.apple.com/lookup?id=497799835"))["results"]
        if app["bundleId"] != "com.apple.dt.Xcode":
            raise ValueError("Unexpected App Store result for Xcode")
        return app["version"]
    if name == "XcodeGen":
        release = json.loads(fetch("https://api.github.com/repos/yonaskolb/XcodeGen/releases/latest"))
        if release["draft"] or release["prerelease"]:
            raise ValueError("Expected a stable XcodeGen release")
        return release["tag_name"].removeprefix("v")
    raise ValueError(f"Unknown host tool: {name}")


def latest(key):
    source, name = key
    if source == "host":
        return latest_host(name)
    if source == "rust":
        manifest = fetch("https://static.rust-lang.org/dist/channel-rust-stable.toml")
        return tomllib.loads(manifest.decode())["pkg"]["rust"]["version"].split()[0]
    if source == "image":
        repo, tag = name.split(":")
        url = f"https://hub.docker.com/v2/namespaces/library/repositories/{repo}/tags/{tag}"
        # Compare the multi-platform index digest, not one host's manifest.
        digest = json.loads(fetch(url))["digest"]
        if not re.fullmatch(DIGEST, digest):
            raise ValueError(f"Invalid Docker Hub digest for {name}")
        return digest
    if source == "crate":
        return stable_crate(name)
    if source == "npm":
        return json.loads(fetch(f"https://registry.npmjs.org/{name}/latest"))["version"]
    if source == "pip":
        return json.loads(fetch(f"https://pypi.org/pypi/{name}/json"))["info"]["version"]
    if source == "action":
        # Match full release tags only. Floating major tags can move ahead of
        # a stable release. Dereference annotated tags to the pinned commit.
        tags = subprocess.check_output(
            ["git", "ls-remote", "--tags", f"https://github.com/{name}.git", "refs/tags/v*"],
            text=True, timeout=60)
        releases = {(tuple(map(int, version.split("."))), bool(peeled)): sha for sha, version, peeled in
                    re.findall(r"^([0-9a-f]+)\s+refs/tags/v(\d+\.\d+\.\d+)(\^\{\})?$", tags, re.M)}
        return releases[max(releases)]
    releases = json.loads(fetch("https://nodejs.org/dist/index.json"))
    return next(item["version"][1:] for item in releases if item["lts"] and "-" not in item["version"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", action="store_true",
                        help="also verify this checkout's installed tools and packages, Python, "
                             "rustup and, on macOS, Xcode and XcodeGen")
    args = parser.parse_args()
    pins = set(check())
    if args.host:
        # Locally installed modules are not required by the scheduled pin audit.
        installed = subprocess.run([sys.executable, ROOT / "scripts/check-installed.py"])
        if installed.returncode:
            raise SystemExit(installed.returncode)
        pins.update(host_tools())
    pins = sorted(pins)
    keys = sorted({(source, name) for source, name, _, _ in pins})
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        releases = dict(zip(keys, pool.map(latest, keys)))
    changes = 0
    for source, name, version, path in pins:
        current = releases[source, name]
        if current != version:
            print(f"{path}  {name} {version} → {current}")
            changes += 1
        elif source == "host":
            print(f"{name} {version} matches stable")
    print(f"Checked {len(keys)} releases across {len(pins)} pins. {changes} need review.")
    base, stable = gpui_versions()
    desktop = runpy.run_path(str(ROOT / "scripts/check-gpui"))["GPUI_VERSION"]
    print(f"GPUI macOS and Windows installer {desktop}, registry base {base}, latest stable {stable}.")
    raise SystemExit(bool(changes) or desktop != stable)
