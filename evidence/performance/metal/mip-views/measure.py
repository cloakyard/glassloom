"""Time the production snapshot methods inside the same offscreen Metal replay."""
import argparse
import ctypes
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import shutil
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
PATCH = ROOT / "patches/gpui-0.2.2-metal-mip-views.patch"
CASES = {
    # Each frame paints eight ordered circular lenses at 2x. Prime with
    # the first strength before interleaving, shrinking or staying deep.
    "odd-mixed": (1919, 1079, 1., (1., .01)),
    "odd-return": (1919, 1079, 1., (.01,)),
    "odd-three": (1919, 1079, 1., (.05,)),
    "aligned-mixed": (1920, 1080, .2, (.2, .01)),
    "aligned-return": (1920, 1080, .2, (.01,)),
    "aligned-three": (1920, 1080, .2, (.05,)),
    "regular": (1920, 1080, .5, (.5,)),
    "clear": (1920, 1080, .2, (0.,)),
}
ROUNDS = 24


def module(name, source):
    def part(start, end):
        index = source.index(start)
        return source[index:source.index(end, index)]
    return ((HERE / "module.rs").read_text().replace("NAME", name)
            .replace("// ENTRY", part("struct GlassBackdrop {", "pub(crate) struct MetalRenderer"))
            .replace("// METHOD", part("    fn snapshot_backdrop(", "    fn draw_quads(")))


def build(work, gpui, profile):
    src = gpui / "src/platform/mac"
    prior = work / "metal_renderer.rs"
    shutil.copyfile(src / prior.name, prior)
    subprocess.run(["patch", "-sR", "-p4", "-i", PATCH], cwd=work,
                   check=True, stdin=subprocess.DEVNULL)
    body = module("before", prior.read_text()) + module("after", (src / prior.name).read_text())
    code = (HERE / "probe.rs").read_text().replace("// MODULES", body)
    (work / "compiled.rs").write_text(code)
    for name in ("glass_region.rs", "glass_sampling.rs"):
        shutil.copyfile(src / name, work / name)
    flags = []
    dirs = [*profile.glob("build/*/*/out"), *profile.glob("build/*/out"), profile / "deps"]
    for path in dirs:
        flags.extend(["-L", f"dependency={path}", "-L", f"native={path}"])
    for name in ("metal", "objc"):
        [lib] = [p for d in dirs for p in d.glob(f"lib{name}-*.rlib")]
        flags.extend(["--extern", f"{name}={lib}"])
    subprocess.run(["rustc", "--edition=2024", "-O", "--crate-type=cdylib", "compiled.rs",
                    "-o", "pool.dylib", *flags], cwd=work, check=True)
    return sha256(code.encode()).hexdigest()


def capture(work, gpui, profile, bindings):
    import numpy as np
    from PIL import Image

    compiled = build(work, gpui, profile)
    (work / ".deps").mkdir()
    (work / ".deps/gpui").symlink_to(gpui, target_is_directory=True)
    (work / "scripts").mkdir()
    shutil.copyfile(ROOT / "scripts/metal-replay.py", work / "scripts/metal-replay.py")
    reference = work / "reference/interaction"
    reference.mkdir(parents=True)
    for name in ("MetalReplay.m", "MetalRegion.rs"):
        shutil.copyfile(ROOT / "reference/interaction" / name, reference / name)
    subprocess.run(["patch", "-s", "-p1", "-i", HERE / "replay.patch"], cwd=reference,
                   check=True, stdin=subprocess.DEVNULL)
    sys.path.insert(0, str(ROOT / "scripts"))
    replay = runpy.run_path(str(work / "scripts/metal-replay.py"))
    metal = replay["Metal"](bindings, work)
    lib = ctypes.CDLL(str(work / "pool.dylib"))
    metal.api.arm.argtypes = [ctypes.c_void_p, ctypes.c_int]
    metal.api.arm.restype = None
    results = {}
    for name, (w, h, prime, strengths) in CASES.items():
        y, x = np.indices((h, w), dtype=np.int32)
        a = (((x + 2*y) // 13) % 2 * 255).astype(np.uint8)
        rgb = np.stack((a, np.roll(a, 11, 1), 255 - a), -1)
        sources = [Image.fromarray(t).convert("RGBA") for t in (rgb, 255 - rgb)]
        pairs = []
        digest = sha256()
        for step in range(-5, ROUNDS):
            source = sources[step % 2]
            lenses = [replay["lens_parameters"](
                w, h/2, prime if step == -5 else strengths[i % len(strengths)],
                cx=w/2 + i*12 + step*.25, dark=False, scale=2, capsule_size=(48, 48),
            ) for i in range(8)]
            outputs = {}
            for arm in (step % 2, 1 - step % 2):
                metal.api.arm(lib.snapshot, arm)
                outputs[arm] = metal.draw(source, lenses, upload=True)
            assert outputs[0][2] == outputs[1][2] == 8
            assert outputs[0][1] == outputs[1][1]
            np.testing.assert_array_equal(outputs[0][0], outputs[1][0])
            if step >= 0:
                pairs.append([step % 2, outputs[0][-1], outputs[1][-1]])
                digest.update(outputs[0][0].tobytes())
        results[name] = dict(rgb=digest.hexdigest(), pairs=pairs)
    return dict(device=metal.device, shader=metal.digest, probe=compiled,
                os=subprocess.check_output(["sw_vers", "-productVersion"], text=True).strip(),
                patch=sha256(PATCH.read_bytes()).hexdigest(),
                validation=os.environ.get("MTL_DEBUG_LAYER") == "1", cases=results)


def report(data):
    # An empty context line in the first captures still had its diff prefix.
    # Removing that space before commit leaves the compiled Rust identical.
    patch = PATCH.read_bytes()
    assert data["patch"] in {sha256(patch).hexdigest(),
                             sha256(patch.replace(b"\n\n", b"\n \n")).hexdigest()}
    assert set(data["cases"]) == set(CASES)
    for name, case in data["cases"].items():
        pairs = case["pairs"]
        assert len(bytes.fromhex(case["rgb"])) == 32 and len(pairs) == ROUNDS
        assert all(first == i % 2 and min(a, b) > 0 for i, (first, a, b) in enumerate(pairs))
        prior, revised = [median(row[index] for row in pairs) for index in (1, 2)]
        gain = median(100 * (1 - b/a) for _, a, b in pairs)
        print(f"{name:15} {prior:.4f} → {revised:.4f} ms {gain:+5.1f}% "
              f"{sum(b < a for _, a, b in pairs)}/{len(pairs)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--gpui", type=Path, default=ROOT / ".deps/gpui")
    parser.add_argument("--profile", type=Path, default=ROOT / "target/debug")
    parser.add_argument("--bindings", type=Path, help="Record a new run using GPUI shader bindings")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Checks require assertions")
    if args.bindings:
        with TemporaryDirectory() as tmp:
            data = capture(Path(tmp), args.gpui.resolve(), args.profile.resolve(), args.bindings.resolve())
        report(data)
        with args.file.open("x") as output:
            json.dump(data, output, indent=2)
            output.write("\n")
    elif args.file.is_dir():
        baseline = None
        for name in ("first", "repeat", "third", "validation", "final"):
            data = json.loads((args.file / f"{name}.json").read_text())
            assert data["validation"] == (name in ("validation", "final"))
            summary = data["probe"], {k: v["rgb"] for k, v in data["cases"].items()}
            if baseline is None:
                baseline = summary
            assert baseline == summary
            print(name, data["device"], data["os"])
            report(data)
    else:
        report(json.loads(args.file.read_text()))
