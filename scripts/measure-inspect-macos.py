#!/usr/bin/env python3
"""Time 30 warm, unchanged CLI replays and check all three keyboard images."""
import json
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
COMMAND = ["node", "site/scripts/inspect.mjs", "run", "native/strength",
           "--backend", "macos", "--scenario", "step-right", "--capture", "frames"]


def replay():
    start = time.monotonic()
    record = json.loads(subprocess.check_output(COMMAND, cwd=ROOT))
    wall = round((time.monotonic() - start) * 1000, 2)
    if record["status"] != "passed" or [a["stage"] for a in record["artifacts"]] != ["initial", "focus", "final"]:
        raise RuntimeError("invalid keyboard replay")
    identity = {key: record[key] for key in ("input", "build", "settings")}
    identity["hashes"] = [a["sha256"] for a in record["artifacts"]]
    sample = {key: round(record[key], 2) for key in
              ("prepareMs", "buildMs", "firstFrameMs", "encodeMs", "replayMs", "elapsedMs")}
    return identity, dict(sample, wallMs=wall)


def main():
    reference, _ = replay()
    samples = []
    for _ in range(30):
        current, sample = replay()
        if current != reference:
            raise RuntimeError("inputs, build, settings or PNGs changed")
        samples.append(sample)
    revision = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip()
    print(json.dumps(dict(command=" ".join(COMMAND), revision=revision, **reference, samples=samples), indent=2))


if __name__ == "__main__":
    main()
