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
from pathlib import Path
import tomllib
from urllib.error import HTTPError
from urllib.request import Request, urlopen

RELEASE = Path(__file__).resolve().parents[1] / "release/0.1.0"
AGENT = "Glassloom release preflight (https://github.com/cloakyard/glassloom)"


def release_packages():
    sums = {}
    for line in (RELEASE/"SHA256SUMS").read_text().splitlines():
        digest, filename = line.split()
        sums[filename] = digest
    lock = tomllib.loads((RELEASE/"Cargo.lock").read_text())
    members = {pkg["name"]: pkg for pkg in lock["package"] if "source" not in pkg}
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


def fetch(url):
    request = Request(url, headers={"User-Agent": AGENT, "Cache-Control": "no-cache"})
    with urlopen(request, timeout=30) as response:
        return response.read()


def published(name, version, checksum):
    try:
        index = fetch(f"https://index.crates.io/{name[:2]}/{name[2:4]}/{name}")
    except HTTPError as error:
        if error.code == 404:
            return False
        raise
    for line in index.splitlines():
        row = json.loads(line)
        if row["name"] == name and row["vers"] == version:
            if row["yanked"] or row["cksum"] != checksum:
                raise ValueError(f"{name} {version} is yanked or differs from the reviewed checksum")
            archive = fetch(f"https://static.crates.io/crates/{name}/{name}-{version}.crate")
            if hashlib.sha256(archive).hexdigest() != checksum:
                raise ValueError(f"Downloaded {name} {version} differs from the reviewed checksum")
            return True
    raise ValueError(f"{name} already exists without {version}. Verify ownership before continuing.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-published", action="store_true",
                        help="also fail when any reviewed version is absent")
    args = parser.parse_args()
    pending = []
    verified = 0
    for name, version, checksum in release_packages():
        if published(name, version, checksum):
            print(f"Verified {name} {version}")
            verified += 1
        else:
            print(f"Pending  {name} {version}")
            pending.append(name)
    print(f"{verified} public archives matched the release manifest. {len(pending)} pending.")
    if pending:
        print("Pending in dependency order:", *pending, sep="\n  ")
    return int(args.require_published and bool(pending))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as exc:
        sys.exit(f"Registry check incomplete: {exc}")
