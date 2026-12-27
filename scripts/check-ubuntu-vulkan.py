#!/usr/bin/env python3
"""Validate a Linux backdrop_regions --lifecycle report and its process exit.

Save stdout as <stem>.json and the shell's exit code as <stem>-status.txt.
The probe prints before Vulkan teardown, so complete JSON alone is insufficient.
"""
import argparse
import json
from pathlib import Path
import re


LEVELS = [1, 2, 3, 4, 5, 5, 1, 1]
ABORT = re.compile(r"\b(?:Aborted|SIGABRT)\b")


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate field {key!r}")
        result[key] = value
    return result


def count(data, key):
    value = data.get(key)
    if type(value) is not int or not 0 <= value < 2**64:
        raise ValueError(f"invalid {key}")
    return value


def report(path):
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
    if not isinstance(data, dict) or not isinstance(data.get("adapter"), str) or not data["adapter"].strip():
        raise ValueError(f"{path.name} missing adapter")
    snapshot, lifecycle = data.get("snapshot"), data.get("lifecycle")
    if not isinstance(snapshot, dict) or not isinstance(lifecycle, dict):
        raise ValueError(f"{path.name} missing snapshot or lifecycle")
    extent = snapshot.get("extent")
    if extent != [3840, 2160] or not all(type(x) is int for x in extent):
        raise ValueError("expected a 3840 × 2160 snapshot")
    # Driver padding and the initial idle state vary across Vulkan adapters.
    if not 0 < count(snapshot, "base_bytes") <= count(snapshot, "full_bytes"):
        raise ValueError("expected positive snapshot bytes, base no larger than full")
    levels = lifecycle.get("levels")
    if levels != LEVELS or not all(type(x) is int for x in levels):
        raise ValueError("unexpected mip levels before or after resize")
    if count(lifecycle, "cycles") != 100 or count(lifecycle, "matching_frames") != 100 * len(LEVELS):
        raise ValueError("expected 100 cycles and 800 matching frames")
    if bool(count(lifecycle, "idle_allocations")) != bool(count(lifecycle, "idle_bytes")):
        raise ValueError("inconsistent idle allocation count and bytes")
    return data


def check(directory, stem="sw-life", discarded=False):
    if not re.fullmatch(r"[\w.-]+", stem) or (discarded and stem == "lifecycle"):
        raise ValueError("expected a separate filename stem for the successful run")
    status = directory / f"{stem}-status.txt"
    if status.read_text(encoding="ascii").strip() != "0":
        raise ValueError(f"{status.name} expected exit 0")
    log = directory / f"{stem}.log"
    if log.exists() and ABORT.search(log.read_text(encoding="utf-8")):
        raise ValueError(f"{log.name} records an abort despite exit 0")
    data = report(directory / f"{stem}.json")
    result = dict(status="passed", exitCode=0, adapter=data["adapter"],
                  snapshot=data["snapshot"], lifecycle=data["lifecycle"])
    if discarded:
        # Retain the initial run as a diagnostic only, even when it printed
        # the same number of matching frames before the process aborted.
        if not ABORT.search((directory / "lifecycle.log").read_text(encoding="utf-8")):
            raise ValueError("lifecycle.log lacks the reported abort")
        initial = report(directory / "lifecycle.json")
        result["discarded"] = dict(adapter=initial["adapter"], reason="aborted")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--stem", default="sw-life", help="filename stem for the successful run (default sw-life)")
    parser.add_argument("--discarded", action="store_true",
                        help="also check the aborted initial lifecycle.json and lifecycle.log")
    args = parser.parse_args()
    try:
        print(json.dumps(check(args.directory, args.stem, args.discarded), indent=2))
    except (OSError, ValueError) as error:
        raise SystemExit(f"Vulkan lifecycle verification failed — {error}") from error


if __name__ == "__main__":
    main()
