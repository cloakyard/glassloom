#!/usr/bin/env python3
"""Check recorded Orbit WebGL requests and the current no-movie WKWebView traces."""
from collections import Counter
import gzip
import json
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1] / "evidence"
RECORDINGS = ROOT / "verification/orbit"
READINESS = ROOT / "interaction/convergence/orbit-webkit/readiness/check.py"


def requests(attempt):
    # Count identical requests separately, even if a driver reuses storage.
    descriptors = Counter()
    storage = 0
    for item in attempt["textures"]:
        width, height, levels = (item[k] for k in ("width", "height", "levels"))
        descriptors[width, height, levels, item.get("foreground", False)] += 1
        for i in range(levels):
            storage += max(1, width >> i) * max(1, height >> i) * 4
    assert storage == attempt["requestedTextureBytes"]
    return descriptors


def check_renderer(report, renderer):
    assert renderer in report["renderer"]
    normal, = report["normal"]
    fresh, = report["single"]
    failed, direct = report["retry"]
    second, fallback = report["blocked"]
    assert failed["injected"] and second["injected"] and fallback["rejected"]
    assert requests(normal) == requests(failed) == requests(second)
    assert requests(fresh) == requests(direct) == Counter({(820, 1180, 4, False): 1, (288, 44, 1, True): 1})
    assert requests(fallback) == requests(direct) + Counter({(820, 1180, 1, False): 1})
    assert fallback["draws"] > direct["draws"] > 0
    shots = direct["screenshots"]
    assert shots == fallback["screenshots"]
    assert shots["initial"] == shots["settled"] != shots["held"]
    print(renderer, "direct and rejected copies matched at rest, held and settled")


def check_allocations(folder):
    reports = []
    for file, renderer in (("metal", "Apple M2 Max"), ("swiftshader", "SwiftShader")):
        report = json.loads((folder / f"{file}.json").read_bytes())
        check_renderer(report, renderer)
        reports.append(report["htmlSha256"])
    assert reports[0] == reports[1]
    return reports[0]


def main():
    check_allocations(RECORDINGS)
    current = RECORDINGS / "runtime"
    digest = check_allocations(current)
    check = runpy.run_path(str(READINESS))["check"]
    verify_cold = runpy.run_path(str(ROOT.parent / "reference/Orbit/WebKit/replay.py"))["verify_cold"]
    with TemporaryDirectory() as temp:
        for family in ("iPhone", "iPad"):
            archive = RECORDINGS / family
            folder = Path(temp) / family
            folder.mkdir()
            device = json.loads((archive / "device.json").read_bytes())
            assert device["type"].split(".")[-1].startswith(family)
            assert device["runtime"].endswith("iOS-27-3") and not device["recordMovie"]
            for name in ("contact", "panel", "single"):
                raw = gzip.decompress((archive / f"{name}.json.gz").read_bytes())
                (folder / f"{name}.json").write_bytes(raw)
            check(folder)
            for study in (RECORDINGS / "cold", current):
                cold = study / family
                metadata = json.loads((cold / "device.json").read_bytes())
                if study == current:
                    assert metadata.pop("htmlSha256") == digest
                assert metadata == dict(device, coldSingle=True)
                isolated = folder / study.name
                isolated.mkdir()
                (isolated / "single.json").write_bytes(gzip.decompress((cold / "single.json.gz").read_bytes()))
                verify_cold(isolated)


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run without -O to enable the replay assertions.")
    main()
