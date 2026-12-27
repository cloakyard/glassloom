"""Build the real path uploader and the preceding vector loops against a release GPUI."""
from argparse import ArgumentParser
from pathlib import Path
import shutil
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
RENDERER = Path("src/platform/mac/metal_renderer.rs")
PATCH = ROOT / "patches/gpui-0.2.2-metal-path-upload.patch"


def extract(source, start, end):
    left = source.index(start)
    return source[left:source.index(end, left)]


def build(release, work):
    renderer = work / RENDERER
    renderer.parent.mkdir(parents=True)
    shutil.copyfile(ROOT / ".deps/gpui" / RENDERER, renderer)
    subprocess.run(["patch", "-sR", "-p1", "-i", PATCH], cwd=work, check=True,
                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
    previous = renderer.read_text()
    types = [extract(previous, name, "\n}") + "\n}" for name in (
        "pub(crate) struct InstanceBuffer {", "#[repr(C)]\npub struct PathRasterizationVertex {",
        "#[repr(C)]\npub struct PathSprite {")]
    before = previous[previous.index("fn draw_paths_to_intermediate("):]
    vertices = extract(before, "let mut vertices = Vec::new();", "        let next_offset")
    sprites = extract(before[before.index("fn draw_paths_from_intermediate("):],
                      "let sprites;", "        align_offset")
    template = (HERE / "bench.rs").read_text()
    source = (template.replace("// INSERT_TYPES", "\n".join(types))
              .replace("// INSERT_VERTICES", vertices)
              .replace("// INSERT_SPRITES", sprites))
    (work / "bench.rs").write_text(source)
    shutil.copyfile(ROOT / "patches/glass_paths.rs", work / "glass_paths.rs")

    dirs = [*release.glob("build/*/*/out"), *release.glob("build/*/out"), release / "deps"]
    flags = []
    for directory in dirs:
        flags.extend(["-L", f"dependency={directory}", "-L", f"native={directory}"])
    for name in ("metal", "gpui"):
        libs = [lib for directory in dirs for lib in directory.glob(f"lib{name}-*.rlib")]
        if len(libs) != 1:
            raise ValueError(f"expected one {name} rlib in {release}, found {len(libs)}")
        flags.extend(["--extern", f"{name}={libs[0]}"])
    subprocess.run(["rustc", "--edition=2024", "-O", "bench.rs", *flags], cwd=work, check=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, required=True)
    parser.add_argument("--build-only", type=Path, help="keep the binary here for repeated timings")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        build(args.release.resolve(), work)
        if args.build_only:
            shutil.copy(work / "bench", args.build_only)
        else:
            subprocess.run([work / "bench"], check=True)
