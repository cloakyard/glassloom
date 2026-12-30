"""Recheck the Windows ARM64 D3D11 transfer and recovery recordings."""
import hashlib
import json
from pathlib import Path
import runpy
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
from button_optics import LIMITS, RIM_LIMITS, RUNS


def read(path):
    return json.loads(path.read_text())


def verify():
    grade = runpy.run_path(str(ROOT / "scripts/verify-windows-snapshots.py"))
    live = runpy.run_path(str(ROOT / "ports/windows/verify-live-window.py"))
    recovery = live["stress_pair"](HERE / "virtio/stress", HERE / "warp/stress")
    assert recovery == read(HERE / "recovery.json")
    schedule = None
    for name, count, prefix in (("virtio", 6, "adapter"), ("warp", 43, "warp")):
        folder = HERE / name
        tests = (folder / "tests.txt").read_text()
        assert f"test result: ok. {count} passed; 0 failed" in tests
        assert f"test {prefix}_refreshes_cached_plans ... " in tests
        assert "aarch64" in tests
        recorded = read(folder / "sha256.json")
        original = read(HERE.parent / name / "sha256.json")
        assert recorded.keys() == original.keys() and len(recorded) == 40
        assert sum(key.startswith("motion/") for key in recorded) == 6
        for key, digest in recorded.items():
            assert len(bytes.fromhex(digest)) == 32
            if not key.startswith("motion/"):
                assert original[key] == digest, key
        images = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in (HERE.parent / "live" / name).glob("*.png")}
        assert len(images) == 11 and images == read(folder / "desktop.json")
        grade["verify"](folder / "snapshots.json")
        rows = read(folder / "snapshots.json")
        sizes = {k: (v["texture_pixels"], v["copied_pixels"]) for k, v in rows.items()}
        assert schedule is None or sizes == schedule
        schedule = sizes
        assert all(0 < copied < texture for texture, copied in sizes.values())
        assert sum(t for t, _ in sizes.values()) == 12_456_840
        assert sum(c for _, c in sizes.values()) == 3_879_044
        assert max(v["max_error"] for v in rows.values()) <= 1
        motion = read(folder / "results.json")
        positions = 0
        for theme in ("light", "dark"):
            for scene, runs in RUNS.items():
                rim, change = RIM_LIMITS[theme][scene]
                for run in runs:
                    row = motion[theme][scene][run]
                    positions += row["positions"]
                    assert row["adjacent"] >= (100 if scene == "stripes" else 70)
                    for key, limit in dict(LIMITS, rim=rim, rim_change=change).items():
                        assert 0 <= row[key] < limit, (name, theme, scene, run, key)
        assert positions == 2021
    for recording in ("plan", "repeat", "opt1"):
        rows = read(HERE / (recording + ".json"))
        for count in (1, 8, 24):
            for movement in (("fixed", "one") if count == 1 else ("fixed", "one", "all")):
                key = f"{count}-{movement}"
                row = rows[key]
                assert row["iterations"] == 4096
                samples = (row["fresh_ns"], row["cached_ns"])
                assert all(len(s) == 12 and min(s) > 0 for s in samples)
                print(recording, key, "median ns", *map(median, samples))


if __name__ == "__main__":
    verify()
