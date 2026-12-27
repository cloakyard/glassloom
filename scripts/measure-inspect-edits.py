#!/usr/bin/env python3
"""Measure a cold native checkout and 30 changes behind a real glass surface."""
import hashlib
import importlib.util
import json
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import time

SPEC = importlib.util.spec_from_file_location("mac", Path(__file__).with_name("inspect-macos.py"))
mac = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mac)


def read(worker, start, generation, root):
    if not select.select([worker.stdout], [], [], 1200 if generation == 1 else 120)[0]:
        raise TimeoutError("native watcher did not respond")
    report = json.loads(worker.stdout.readline())
    wall = mac.elapsed(start)
    if report["status"] != "passed" or report["generation"] != generation:
        raise RuntimeError(f"generation {generation} failed at {report.get('reason', 'checks')}")
    artifact, = report["artifacts"]
    image = (root / artifact["path"]).read_bytes()
    if artifact["stage"] != "final" or hashlib.sha256(image).hexdigest() != artifact["sha256"]:
        raise RuntimeError("missing or stale image")
    sample = {k: round(report[k], 2) for k in
              ["prepareMs", "buildMs", "firstFrameMs", "encodeMs", "replayMs", "elapsedMs"]}
    return dict(sample, wallMs=wall), report, artifact["sha256"]


def measure(root):
    mac.sync(root, {**mac.sources()[1], "scripts/inspect-macos.py": Path(mac.__file__).read_bytes()})
    example = root / mac.CATALOG["native/strength"]["source"]
    original = example.read_bytes()
    if original.count(b".left(px(58.))") != 1:
        raise RuntimeError("the glass backdrop fixture changed")
    changed = original.replace(b".left(px(58.))", b".left(px(61.))")
    command = ["scripts/inspect-macos.py", "watch", "native/strength", "--scenario", "step-right", "--jsonl"]
    start = time.monotonic()
    with subprocess.Popen([sys.executable, *command], cwd=root, stdout=subprocess.PIPE) as worker:
        try:
            cold, first, image = read(worker, start, 1, root)
            expected = {58: [first["input"], image]}
            samples = []
            for index in range(30):
                left = 58 if index % 2 else 61
                start = time.monotonic()
                example.write_bytes(original if left == 58 else changed)
                sample, record, image = read(worker, start, index + 2, root)
                key = [record["input"], image]
                if expected.setdefault(left, key) != key or record["settings"] != first["settings"]:
                    raise RuntimeError("inconsistent input, pixels or settings")
                if any(a == b for a, b in zip(expected[58], expected[61])):
                    raise RuntimeError("edit did not change both source and pixels")
                samples.append(dict(sample, left=left))
        finally:
            worker.terminate()
            worker.wait(timeout=10)
    revision = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=mac.ROOT, text=True).strip()
    return dict(command="python3 " + " ".join(command), revision=revision, settings=first["settings"],
                inputAndImage=expected, cold=cold, samples=samples)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        print(json.dumps(measure(Path(directory)), indent=2))
