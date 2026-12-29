"""Compare GPU command times for two Rust snapshot plans on the same Metal pipeline."""
import argparse
import ctypes
from hashlib import sha256
import json
from pathlib import Path
import runpy
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
BEFORE = "f22fcb12c98b4926d103250d0d21c8c917cd6fe8"
CASES = ((127, 64), (128, 64), (128, 76), (136, 80), (144, 88), (180, 108))


def capture(build, work):
    import numpy as np
    from PIL import Image
    sys.path.insert(0, str(ROOT / "scripts"))
    replay = runpy.run_path(str(ROOT / "scripts/metal-replay.py"))
    metal = replay["Metal"](build, work)
    files = ("glass_region.rs", "glass_sampling.rs", "glass_upload.rs")
    folder = Path(".deps/gpui/src/platform/mac")
    for name in files:
        src = (ROOT / "patches" / name).read_bytes()
        assert src == (ROOT / folder / name).read_bytes(), "Run scripts/prepare first"
        previous = work / folder / name
        previous.parent.mkdir(parents=True, exist_ok=True)
        previous.write_bytes(subprocess.check_output(["git", "show", f"{BEFORE}:patches/{name}"], cwd=ROOT))
    source = Path("reference/interaction/MetalRegion.rs")
    (work / source).parent.mkdir(parents=True)
    (work / source).write_bytes((ROOT / source).read_bytes())
    subprocess.run(["rustc", "--crate-type=cdylib", "--edition=2024", "-O", source,
                    "-o", "old.dylib"], cwd=work, check=True)
    old = ctypes.CDLL(str(work / "old.dylib"))
    old.plan_passes.argtypes = metal.planner.plan_passes.argtypes
    old.plan_passes.restype = None
    planners = {"before": old, "after": metal.planner}
    report = dict(os=subprocess.check_output(["sw_vers", "-productVersion"], text=True).strip(),
                  device=metal.device, shader=metal.digest, before=BEFORE,
                  region=sha256((ROOT / folder / files[0]).read_bytes()).hexdigest(), runs=[])
    with Image.open(ROOT / "reference/groups/rocket.png") as photo:
        for repeat in range(2):
            rows = {}
            report["runs"].append(rows)
            for x, y in (reversed(CASES) if repeat else CASES):
                art = photo.convert("RGBA").resize((16*x, 12*y))
                lenses = [replay["lens_parameters"](art.width, (2*i+1)*y, 0., cx=(2*j+1)*x,
                                                    dark=True, scale=2, group=(2, 8, 32))
                          for i in range(6) for j in range(8)]
                row = rows[f"{x}x{y}"] = {}
                outputs = []
                for name, planner in planners.items():
                    metal.planner = planner
                    frame, pixels, passes, _ = metal.draw(art, lenses, upload=True)
                    np.testing.assert_array_equal(frame, metal.draw(art, lenses, "sequential")[0])
                    outputs.append(frame)
                    row[name] = dict(pixels=pixels, passes=passes, gpu_ms=[])
                row["max_difference"] = int(abs(outputs[0].astype(int) - outputs[1]).max())
                for i in range(44):
                    for name in (reversed(planners) if (repeat + i) % 2 else planners):
                        metal.planner = planners[name]
                        _, _, _, ms = metal.draw(art, lenses, upload=True)
                        if i >= 4:
                            row[name]["gpu_ms"].append(round(ms, 6))
    return report


def review(data):
    assert data["before"] == BEFORE and len(data["runs"]) == 2
    print("pitch | passes | pixels | median ms | p95 ms | pairs faster | max channel error")
    for run in data["runs"]:
        assert set(run) == {f"{x}x{y}" for x, y in CASES}
        for key, row in run.items():
            a, b = row["before"], row["after"]
            assert 0 <= row["max_difference"] <= 4
            assert 0 < b["pixels"] <= a["pixels"] and 0 < b["passes"] <= a["passes"]
            assert (a["passes"], b["passes"]) == {
                "127x64": (47, 47), "128x64": (47, 6), "128x76": (48, 2)
            }.get(key, (2, 2))
            first, second = a["gpu_ms"], b["gpu_ms"]
            assert len(first) == len(second) == 40 and min(first + second) > 0
            # Nearest rank, 38th of 40 samples.
            print(key, f'{a["passes"]} → {b["passes"]}', f'{a["pixels"]} → {b["pixels"]}',
                  f"{median(first):.3f} → {median(second):.3f}",
                  f"{sorted(first)[37]:.3f} → {sorted(second)[37]:.3f}",
                  sum(y < x for x, y in zip(first, second)), row["max_difference"], sep=" | ")


def check_layouts(data):
    layouts = json.loads((HERE / "dense-layouts.json").read_text())
    assert len(layouts) == 314 and all(row["sequential_max"] == 0 for row in layouts.values())
    assert all(row["conservative_max"] <= 4 and row["conservative_mean"] < .1
               for row in layouts.values())
    for run in data["runs"]:
        for key, row in run.items():
            grid = layouts["grid-" + key.replace("x", "-")]
            assert all(grid[k] == row["after"][k] for k in ("pixels", "passes"))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to verify the samples")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, help="GPUI OUT_DIR with scene.h and stitched_shaders.metal")
    parser.add_argument("report", type=Path, nargs="?", default=HERE / "dense.json")
    args = parser.parse_args()
    if args.build:
        if args.report.exists():
            parser.error("Choose a new report path for a fresh capture")
        with TemporaryDirectory() as tmp:
            results = capture(args.build, Path(tmp))
        with args.report.open("x") as stream:
            json.dump(results, stream, indent=2)
            stream.write("\n")
    data = json.loads(args.report.read_text())
    review(data)
    if args.report.resolve() == HERE / "dense.json":
        check_layouts(data)
