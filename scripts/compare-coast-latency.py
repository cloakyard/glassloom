#!/usr/bin/env python3
"""Combine reversed, paired hardware runs from measure-coast-latency.mjs."""
import argparse
import json
import math
from pathlib import Path
from statistics import median


def load(path):
    rows = {}
    for line in path.read_text().splitlines():
        row = json.loads(line)
        key = (row["backend"], row["width"])
        if key in rows:
            raise ValueError(f"Duplicate renderer and width in {path}")
        gpu = row["hardware"]
        if key[0] == "WebGPU":
            if not gpu.get("vendor") or not gpu.get("architecture") or gpu.get("isFallbackAdapter") is not False:
                raise ValueError("Expected a hardware WebGPU adapter")
        elif not gpu or any(name in gpu.lower() for name in ("swiftshader", "llvmpipe", "software")):
            raise ValueError("Expected a hardware WebGL driver")
        if len(row["pairs"]) != 8 or any(len(pair) != 2 for pair in row["pairs"]):
            raise ValueError("Expected eight complete pairs after warm-up")
        for pair in row["pairs"]:
            for sample in pair:
                times = [sample[k] for k in ("interactive", "art", "firstState", "live", "nextFrame")]
                if not all(type(v) in (int, float) and math.isfinite(v) and v >= 0 for v in times) or times != sorted(times):
                    raise ValueError("Invalid page clock or startup order")
        rows[key] = row
    if rows.keys() != {(api, width) for api in ("WebGPU", "WebGL 2") for width in (402, 820)}:
        raise ValueError("Expected both renderers and both widths")
    return rows


def compare(forward, reverse):
    left, right = load(forward), load(reverse)
    reference = left["WebGPU", 402]
    versions, browser = reference["versions"], reference["browser"]
    if len(versions) != 2 or versions[0] == versions[1]:
        raise ValueError("Expected two distinct package IDs")
    result = []
    for (backend, width), row in sorted(left.items()):
        other = right[backend, width]
        if row["versions"] != versions or other["versions"] != versions[::-1]:
            raise ValueError("Rebuild the second run with the package arguments reversed")
        if (row["browser"] != browser or other["browser"] != browser or
                row["hardware"] != other["hardware"] or row["hardware"] != left[backend, 402]["hardware"]):
            raise ValueError("Browser or rendering device changed")
        pairs = row["pairs"] + [pair[::-1] for pair in other["pairs"]]
        metrics = {}
        for field in ("live", "nextFrame"):
            times = [[round(t[field] - t["interactive"], 3) for t in pair] for pair in pairs]
            before, after = map(median, zip(*times))
            metrics[field] = {"before": round(before, 4), "after": round(after, 4),
                              "fasterPairs": sum(b < a for a, b in times)}
        result.append(dict(backend=backend, width=width, pairs=len(pairs), **metrics))
    return dict(browser=browser, versions=versions, units="median ms since interactive", results=result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("forward", type=Path)
    parser.add_argument("reverse", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.forward, args.reverse), indent=2))
