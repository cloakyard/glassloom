"""Measure private and transient GPUI path targets and compare resolved pixels offscreen."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
RENDERER = Path("src/platform/mac/metal_renderer.rs")
PATCH = ROOT/"patches/gpui-0.2.2-metal-path-target.patch"


def segment(source, start, end):
    a = source.index(start)
    return source[a:source.index(end, a)]


def replace(source, before, after):
    assert source.count(before) == 1, f"Expected one {before}"
    return source.replace(before, after)


def extract(source, baseline):
    # Leave production code intact. Force the unsupported and null-result
    # branches in two separately named copies of its allocation methods.
    end = "    pub fn update_transparency"
    prepare = "    fn prepare_path_intermediate_textures"
    targets = segment(source, "    pub fn update_drawable_size", end)
    private = segment(baseline, prepare, end).replace(prepare, "    fn prepare_private")
    transient = segment(source, prepare, end)
    unsupported = replace(transient, "self.device.supports_family(metal::MTLGPUFamily::Apple1)", "false")
    declined = replace(transient, "unsafe { msg_send![&*self.device, newTextureWithDescriptor: descriptor] }",
                       "std::ptr::null_mut()")
    assert "MTLStorageMode::Memoryless" in transient and "MTLStorageMode::Private" in private
    targets += private
    for name, methods in (("unsupported", unsupported), ("declined", declined)):
        targets += methods.replace(prepare, "    fn prepare_"+name).replace("path_msaa_texture", "msaa_"+name)

    declarations = [
        next(line for line in source.splitlines() if line.startswith("const PATH_SAMPLE_COUNT:")),
        segment(source, "#[repr(C)]\npub struct PathRasterizationVertex", "impl MetalRenderer"),
        segment(source, "#[repr(C)]\nenum PathRasterizationInputIndex", "\n}").rstrip()+"\n}",
        segment(source, "fn build_path_rasterization_pipeline_state(", "// Align to multiples"),
    ]
    draw = segment(source, "    fn draw_paths_to_intermediate(", "    fn draw_shadows(")
    assert "MTLStoreAction::MultisampleResolve" in draw
    if "glass_paths::vertices" in draw:
        # Exercise the actual managed buffer layout, both Metal bindings,
        # and the original attachment and draw calls in the same pass.
        declarations.extend([
            segment(source, "pub(crate) struct InstanceBuffer {", "\n}") + "\n}",
            segment(source, "#[repr(C)]\npub struct PathSprite {", "\n}") + "\n}",
            segment(source, "fn align_offset(", "\n}") + "\n}",
        ])
        targets += draw
        attachment = ""
    else:
        # Original pre-uploader fixture at 61effe1c4.
        attachment = segment(draw, "        let render_pass_descriptor =", "        command_encoder.set_render_pipeline_state")
    unit = (HERE/"probe.rs").read_text()
    unit = replace(unit, "// TYPES_AND_PIPELINE", "\n".join(declarations))
    unit = replace(unit, "    // TARGET_METHODS", targets)
    return replace(unit, "        // PATH_ATTACHMENT", attachment)


def build(work, release, renderer):
    baseline = work/RENDERER
    baseline.parent.mkdir(parents=True)
    baseline.write_bytes(renderer.read_bytes())
    subprocess.run(["patch", "-sR", "-p1", "-i", PATCH], cwd=work, check=True,
                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
    source = extract(renderer.read_text(), baseline.read_text())
    (work/"probe.rs").write_text(source)
    dirs = [*release.glob("build/*/*/out"), *release.glob("build/*/out"), release/"deps"]
    flags = []
    extra = {}
    if "glass_paths::vertices" in source:
        upload = renderer.with_name("glass_paths.rs").read_bytes()
        (work/"glass_paths.rs").write_bytes(upload)
        fixtures = (HERE/"fixtures.rs").read_bytes()
        (work/"fixtures.rs").write_bytes(fixtures)
        extra.update(uploaderSha256=sha256(upload).hexdigest(), fixtureSha256=sha256(fixtures).hexdigest())
        flags.extend(["--cfg", "uploader"])
        if "pub struct PathRasterizationStyle" in source:
            flags.extend(["--cfg", "compact"])
            extra["layout"] = "compact"
        else:
            extra["layout"] = "inline"
    for directory in dirs:
        flags.extend(["-L", f"dependency={directory}", "-L", f"native={directory}"])
    for lib in ("metal", "objc", "cocoa", "foreign_types", "gpui"):
        paths = [p for d in dirs for p in d.glob(f"lib{lib}-*.rlib")]
        if len(paths) != 1:
            raise ValueError(f"Expected one {lib} rlib in {release}, found {len(paths)}")
        flags.extend(["--extern", f"{lib}={paths[0]}"])
    shaders, = (d/"stitched_shaders.metal" for d in dirs if (d/"stitched_shaders.metal").exists())
    assert ("PathRasterizationStyle" in shaders.read_text()) == (extra.get("layout") == "compact"), \
        "Renderer and stitched Metal shader disagree about the path layout"
    (work/"stitched_shaders.metal").write_bytes(shaders.read_bytes())
    subprocess.run(["rustc", "--edition=2024", "probe.rs", "-o", "probe", *flags], cwd=work, check=True)
    return dict(rendererSha256=sha256(renderer.read_bytes()).hexdigest(), patchSha256=sha256(PATCH.read_bytes()).hexdigest(),
                sourceSha256=sha256(source.encode()).hexdigest(), shadersSha256=sha256(shaders.read_bytes()).hexdigest(), **extra)


def measure(work, require_memoryless, gradients=False):
    command = [work/"probe"]
    if gradients:
        command.append("--gradients")
    output = subprocess.check_output(command, cwd=work, text=True)
    gpu, *lines = output.splitlines()
    runs = {}
    for line in lines:
        mode, start, step, w, h, storage, color, msaa = line.split()
        name = f"{start}-{step}"
        if name not in runs:
            raw = (work/(name+".bgra")).read_bytes()
            assert len(raw) == int(w)*int(h)*4
            # Reject blank or single-coverage controls even when the two paths agree.
            alpha = set(raw[3::4])
            assert {0, 255} <= alpha and len(alpha) > 4
            if gradients:
                assert len(alpha) >= 32, "Expected varying opacity across the gradient"
            runs[name] = dict(viewport=f"{w}x{h}", resolveBytes=int(color), bgraSha256=sha256(raw).hexdigest(),
                              alphaLevels=len(alpha), msaa={})
        row = runs[name]
        assert row["viewport"] == f"{w}x{h}" and row["resolveBytes"] == int(color) > 0
        assert mode not in row["msaa"]
        row["msaa"][mode] = dict(storage=storage, bytes=int(msaa))
    assert len(runs) == 9
    for name, row in runs.items():
        modes = row["msaa"]
        assert modes["private"] == modes["unsupported"] == modes["declined"]
        assert modes["private"]["storage"] == "Private" and modes["private"]["bytes"] > 0
        assert modes["production"]["storage"] in ("Memoryless", "Private")
        if require_memoryless:
            assert modes["production"] == dict(storage="Memoryless", bytes=0), name
        if name.endswith("-reuse"):
            first = runs[name.replace("-reuse", "-first")]
            assert first["bgraSha256"] != row["bgraSha256"] and first["msaa"] == modes
    return dict(gpu=gpu, resolvedFrames=len(runs), byteExactComparisons=3*len(runs), runs=runs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    if not __debug__:
        parser.error("Run without -O for validation")
    parser.add_argument("--gradients", action="store_true",
                        help="Draw clipped sRGB and Oklab gradients through the managed instance buffer")
    parser.add_argument("--release", type=Path, required=True)
    parser.add_argument("--renderer", type=Path, default=ROOT/".deps/gpui"/RENDERER)
    parser.add_argument("--work", type=Path, help="Parent for temporary compiler and readback files")
    parser.add_argument("--require-memoryless", action="store_true",
                        help="Require a Memoryless attachment with zero allocatedSize in all production draws")
    args = parser.parse_args()
    with TemporaryDirectory(dir=args.work) as scratch:
        work = Path(scratch).resolve()
        hashes = build(work, args.release.resolve(), args.renderer.resolve())
        if args.gradients and "layout" not in hashes:
            parser.error("--gradients needs the managed path uploader")
        measurements = measure(work, args.require_memoryless, args.gradients)
        if args.gradients:
            measurements["gradients"] = True

    def version(*command):
        return subprocess.check_output(command, text=True).strip()

    report = dict(macOS=version("sw_vers", "-productVersion"), build=version("sw_vers", "-buildVersion"),
                  xcode=version("xcodebuild", "-version"), rust=version("rustc", "--version"),
                  metalDebugLayerRequested=os.environ.get("MTL_DEBUG_LAYER") == "1",
                  **hashes, **measurements)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
