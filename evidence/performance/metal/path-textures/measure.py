"""Compare eager and lazy GPUI path textures with a prepared renderer and built rlibs."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
RENDERER = Path("src/platform/mac/metal_renderer.rs")
PATCH = ROOT / "patches/gpui-0.2.2-metal-lazy-paths.patch"


def command(*args):
    return subprocess.check_output(args, text=True).strip()


def compile_probe(work, name, source, flags):
    start = source.index("    pub fn update_drawable_size")
    methods = source[start:source.index("    pub fn update_transparency", start)]
    constant = next(line for line in source.splitlines() if line.startswith("const PATH_SAMPLE_COUNT:"))
    if name == "eager":
        assert "self.update_path_intermediate_textures(device_pixels_size);" in methods
        methods += "fn prepare_path_intermediate_textures(&self, _: &Scene, _: Size<DevicePixels>) {}"
    else:
        assert "self.prepare_path_intermediate_textures(scene, viewport_size);" in source
    template = (HERE / "probe.rs").read_text()
    unit = work / f"{name}.rs"
    unit.write_text(template.replace("// INSERT_METHODS", methods) + constant)
    subprocess.run(["rustc", "--edition=2024", unit, "-o", work / name, *flags], check=True)


def measure(work, name):
    gpu, *lines = command(work / name).splitlines()
    rows = []
    for line in lines:
        width, height, step, w, h, count, color, msaa = line.split()
        rows.append(dict(start=f"{width}x{height}", step=step, viewport=f"{w}x{h}",
                         newTextures=int(count), resolveBytes=int(color), msaaBytes=int(msaa),
                         retainedBytes=int(color) + int(msaa)))
    return gpu, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, required=True, help="Cargo release directory")
    parser.add_argument("--renderer", type=Path, default=ROOT / ".deps/gpui" / RENDERER)
    args = parser.parse_args()
    dirs = list(args.release.glob("build/*/*/out")) + [args.release / "deps"]
    flags = []
    for directory in dirs:
        flags.extend(["-L", f"dependency={directory}", "-L", f"native={directory}"])
    for name in ("metal", "objc", "cocoa", "gpui"):
        libs = [lib for directory in dirs for lib in directory.glob(f"lib{name}-*.rlib")]
        if len(libs) != 1:
            parser.error(f"expected one {name} rlib in {args.release}, found {len(libs)}")
        flags.extend(["--extern", f"{name}={libs[0]}"])

    with tempfile.TemporaryDirectory() as path:
        work = Path(path)
        baseline = work / RENDERER
        baseline.parent.mkdir(parents=True)
        baseline.write_bytes(args.renderer.read_bytes())
        # This historical comparison isolates allocation timing. Use the
        # original private MSAA attachments for both arms even on Apple GPUs.
        if "fn path_msaa_texture(" in baseline.read_text():
            target = ROOT / "patches/gpui-0.2.2-metal-path-target.patch"
            subprocess.run(["patch", "-sR", "-p1", "-i", target], cwd=work, check=True,
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
        lazy_source = baseline.read_text()
        subprocess.run(["patch", "-sR", "-p1", "-i", PATCH], cwd=work, check=True,
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
        compile_probe(work, "eager", baseline.read_text(), flags)
        compile_probe(work, "lazy", lazy_source, flags)
        gpu, eager = measure(work, "eager")
        gpu2, lazy = measure(work, "lazy")
    assert gpu == gpu2
    assert [r["newTextures"] for r in eager] == [2, 0, 2, 2, 0] * 2
    assert [r["newTextures"] for r in lazy] == [0, 2, 0, 0, 2] * 2
    for old, new in zip(eager, lazy):
        assert all(old[k] == new[k] for k in ("viewport", "start", "step"))
        assert old["resolveBytes"] > 0 and old["msaaBytes"] > 0
        if new["step"] in ("pathless", "shrink"):
            assert new["retainedBytes"] == 0
        else:
            assert (old["resolveBytes"], old["msaaBytes"]) == (new["resolveBytes"], new["msaaBytes"])
    result = dict(gpu=gpu, macOS=command("sw_vers", "-productVersion"),
                  build=command("sw_vers", "-buildVersion"), xcode=command("xcodebuild", "-version"),
                  rust=command("rustc", "--version"),
                  rendererSha256=hashlib.sha256(args.renderer.read_bytes()).hexdigest(),
                  patchSha256=hashlib.sha256(PATCH.read_bytes()).hexdigest(), eager=eager, lazy=lazy)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
