"""Check each alternating run, summarize all samples and keep slower results."""
import json
from pathlib import Path
import runpy
import statistics
import sys

HERE = Path(__file__).resolve().parent
SCENES = [(390, 740, 1), (390, 740, 1.5), (390, 740, 2), (1024, 768, 2), (1920, 1080, 2)]


def stats(samples):
    assert len(samples) % 20 == 0 and all(isinstance(s, int) and s > 0 for s in samples)
    return dict(median_us=statistics.median(samples), p95_us=sorted(samples)[len(samples)*19//20-1])


def check_recovery(package, chromium):
    recovery = json.loads((HERE / "recovery.json").read_text())
    assert recovery["module"] == package and recovery["chromium"] == chromium
    assert recovery["cycles"] == 100
    phases = ["active", "rotated", "panel-restored", "suspended", "tab-restored", "page-restored", "destroyed"]
    for driver, backend in (("software", "WebGPU"), ("software", "WebGL 2"), ("hardware", "WebGPU")):
        rows = [s for s in recovery[driver] if s["backend"] == backend]
        assert [s["phase"] for s in rows] == phases
        for row in rows:
            if driver == "hardware":
                assert row["module"] == package and row["adapter"]["vendor"] == "apple"
                assert row["adapter"]["isFallbackAdapter"] is False
            phase = row["phase"]
            for key in ("bufferBytes", "textureBytes"):
                assert rows[0][key] > 0
                assert row[key] == (0 if phase in ("suspended", "destroyed") else rows[0][key])
            if phase == "rotated" or phase.endswith("-restored"):
                times = row["firstFrameMs"]
                assert times["samples"] == (200 if phase == "rotated" else 100)
                assert 0 < times["p50"] <= times["p95"] <= times["max"]
        print(driver, backend, "page restore p95 (ms)", rows[-2]["firstFrameMs"]["p95"])


def run():
    data = [json.loads((HERE/f"run-{i}.json").read_text()) for i in range(1, 4)]
    for trial in data:
        assert trial["before"] != trial["after"] and not trial["adapter"]["isFallbackAdapter"]
        for key in ("before", "after", "adapter", "chromium"):
            assert trial[key] == data[0][key]
        assert [(s["width"], s["height"], s["scale"]) for s in trial["series"]] == SCENES
    check_recovery(data[0]["after"], data[0]["chromium"])
    scripts = HERE.parents[2] / "scripts"
    sys.path.insert(0, str(scripts))
    dock = runpy.run_path(str(scripts / "check-webkit-dock-scale"))
    for model in dock["MODELS"]:
        report = json.loads((HERE / f"{model}.json").read_text())
        assert report["packages"] == {"previous": data[0]["before"], "current": data[0]["after"]}
        dock["verify"](report, model, regression=True)
    for scene, runs in zip(SCENES, zip(*(d["series"] for d in data), strict=True), strict=True):
        combined = {"before": [], "after": []}
        for item in runs:
            hashes = item["hashes"]
            assert hashes == runs[0]["hashes"] and len(hashes) == len(set(hashes)) == 8
            assert all(len(bytes.fromhex(h)) == 32 for h in hashes)
            for name, samples in combined.items():
                values = item["samples"][name]
                assert len(values) == 160 and item["summary"][name] == stats(values)
                samples.extend(values)
        print(scene, {name: stats(samples) for name, samples in combined.items()})


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable Python assertions")
    run()
