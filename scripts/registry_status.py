#!/usr/bin/env python3
"""Check the reviewed release against the public sparse index and downloadable archives."""
import os
import sys

if sys.version_info < (3, 11):
    python = os.environ.pop("PYTHON", None)
    if python and __name__ == "__main__":
        os.execvp(python, [python, *sys.argv])
    raise SystemExit("Use Python 3.11 or newer, e.g. PYTHON=python3.12 python3 scripts/registry_status.py")

import argparse
from graphlib import TopologicalSorter
import hashlib
import json
import re
from pathlib import Path
import shlex
import subprocess
import tempfile
import tomllib
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
VERSION = (ROOT / "release/stable-version").read_text().strip()
if not re.fullmatch(r"\d+\.\d+\.\d+", VERSION):
    raise ValueError("Expected a stable Glassloom release")
RELEASE = ROOT / "release" / VERSION
AGENT = "Glassloom release preflight (https://github.com/cloakyard/glassloom)"


def release_packages(release=RELEASE):
    sums = {}
    for line in (release/"SHA256SUMS").read_text().splitlines():
        digest, filename = line.split()
        if filename in sums:
            raise ValueError(f"Duplicate release archive {filename}")
        sums[filename] = digest
    lock = tomllib.loads((release/"Cargo.lock").read_text())
    members = {pkg["name"]: pkg for pkg in lock["package"] if "source" not in pkg}
    if {pkg["version"] for pkg in members.values()} != {release.name}:
        raise ValueError("Release directory and package versions disagree")
    graph = {}
    for name, pkg in members.items():
        deps = [dep.split()[0] for dep in pkg.get("dependencies", [])]
        graph[name] = [dep for dep in deps if dep in members]
    expected = {f"{name}-{pkg['version']}.crate" for name, pkg in members.items()}
    if set(sums) != expected:
        raise ValueError("Release lockfile and checksum manifest disagree on the package set")
    for name in TopologicalSorter(graph).static_order():
        version = members[name]["version"]
        yield name, version, sums[f"{name}-{version}.crate"]


def version_key(version):
    return tuple(int(part) for part in version.split("."))


def releases(directory):
    return sorted((p for p in directory.iterdir() if p.is_dir() and re.fullmatch(r"\d+\.\d+\.\d+", p.name)),
                  key=lambda p: version_key(p.name))


def reviewed_history(release):
    """Index older reviewed checksums per crate, including crates added mid-series."""
    history = {}
    for prior in releases(release.parent):
        if version_key(prior.name) >= version_key(release.name):
            break
        for name, version, digest in release_packages(prior):
            history.setdefault(name, {})[version] = digest
    return history


def fetch(url):
    request = Request(url, headers={"User-Agent": AGENT, "Cache-Control": "no-cache"})
    with urlopen(request, timeout=30) as response:
        return response.read()


def published(name, version, checksum, previous=None):
    try:
        index = fetch(f"https://index.crates.io/{name[:2]}/{name[2:4]}/{name}")
    except HTTPError as error:
        if error.code == 404 and previous is None:
            error.close()
            return False
        raise
    rows = [json.loads(line) for line in index.splitlines()]
    for row in rows:
        if row["name"] == name and row["vers"] == version:
            if row["yanked"] or row["cksum"] != checksum:
                raise ValueError(f"{name} {version} is yanked or differs from the reviewed checksum")
            archive = fetch(f"https://static.crates.io/crates/{name}/{name}-{version}.crate")
            if hashlib.sha256(archive).hexdigest() != checksum:
                raise ValueError(f"Downloaded {name} {version} differs from the reviewed checksum")
            return True
    # An absent update is safe to rehearse only when the entire existing
    # history matches, including the package name and every prior checksum.
    known = {r["vers"]: r["cksum"] for r in rows if r["name"] == name and not r["yanked"]}
    if previous and len(rows) == len(previous) and known == previous:
        return False
    raise ValueError(f"{name} already exists without {version}. Verify ownership before continuing.")


def check_candidate(candidate, release, pending):
    """Rehearse the exact remaining upload from a retained, trusted workspace."""
    work = candidate.resolve() / "workspace"
    if (work / "Cargo.lock").read_bytes() != (release / "Cargo.lock").read_bytes():
        raise ValueError("Candidate lockfile differs from the reviewed release")
    command = ["cargo", "publish", "--registry", "crates-io", "--locked", "--no-verify"]
    expected = {}
    for name, checksum in pending.items():
        command.extend(["--package", name])
        expected[f"{name}-{release.name}.crate"] = checksum

    # The workspace may have changed since packaging. Never trust an earlier
    # archives/ directory or a stale dry run in the workspace's target/.
    with tempfile.TemporaryDirectory() as target:
        # Cargo stages tmp-registry in build.build-dir, which can be shared
        # across workspaces even with --target-dir. Isolate both locations
        # for this subprocess without changing the caller's Cargo settings.
        env = dict(os.environ, CARGO_BUILD_BUILD_DIR=target, CARGO_TARGET_DIR=target)
        subprocess.run([*command, "--dry-run", "--target-dir", target], cwd=work, check=True, env=env)
        registry = Path(target) / "package/tmp-registry"
        files = {path.name: path for path in registry.glob("*.crate")}
        if files.keys() != expected.keys():
            raise ValueError(f"Unexpected dry-run package set: {sorted(files.keys() ^ expected.keys())}")
        for filename, path in files.items():
            if hashlib.sha256(path.read_bytes()).hexdigest() != expected[filename]:
                raise ValueError(f"Publish dry run differs from the reviewed {filename}")
    print(f"Matched all {len(expected)} pending archives. Nothing uploaded.")
    print(f"After the release checks pass, run from {work}:")
    print(shlex.join(command))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--require-published", action="store_true",
                      help="also fail when any reviewed version is absent")
    mode.add_argument("--candidate", type=Path,
                      help="dry-run only pending packages from a trusted check-registry prepare directory")
    reviewed = releases(RELEASE.parent)
    parser.add_argument("--version", choices=[p.name for p in reviewed],
                        help="defaults to the public release or the candidate's reviewed lockfile")
    args = parser.parse_args()
    release = ROOT / "release" / args.version if args.version else RELEASE
    if args.candidate:
        # A future release can be under review while public checks still
        # target the preceding release. Identify the candidate before asking
        # the registry, even if there are no packages left to publish.
        lock = (args.candidate / "workspace/Cargo.lock").read_bytes()
        matches = [p for p in reviewed if (p / "Cargo.lock").is_file() and (p / "Cargo.lock").read_bytes() == lock]
        if len(matches) != 1 or (args.version and matches[0] != release):
            raise ValueError("Candidate lockfile differs from the reviewed release")
        release, = matches
    previous = reviewed_history(release)
    pending = {}
    verified = 0
    for name, version, checksum in release_packages(release):
        if published(name, version, checksum, previous.get(name)):
            print(f"Verified {name} {version}")
            verified += 1
        else:
            print(f"Pending  {name} {version}")
            pending[name] = checksum
    print(f"{verified} public archives matched the release manifest. {len(pending)} pending.")
    if pending:
        print("Pending in dependency order:", *pending, sep="\n  ")
        if args.candidate:
            check_candidate(args.candidate, release, pending)
    return int(args.require_published and bool(pending))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Registry check incomplete: {exc}")
