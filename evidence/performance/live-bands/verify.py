"""Check each alternating run, summarize all samples and keep slower results."""
import json
from pathlib import Path
import statistics

HERE = Path(__file__).resolve().parent
SCENES = [(390, 740, 1), (390, 740, 1.5), (390, 740, 2), (1024, 768, 2), (1920, 1080, 2)]


def stats(samples):
    assert len(samples) % 20 == 0 and all(isinstance(s, int) and s > 0 for s in samples)
    return dict(median_us=statistics.median(samples), p95_us=sorted(samples)[len(samples)*19//20-1])


def run():
    data = [json.loads((HERE/f"run-{i}.json").read_text()) for i in range(1, 4)]
    for trial in data:
        assert trial["before"] != trial["after"] and not trial["adapter"]["isFallbackAdapter"]
        for key in ("before", "after", "adapter", "chromium"):
            assert trial[key] == data[0][key]
        assert [(s["width"], s["height"], s["scale"]) for s in trial["series"]] == SCENES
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
