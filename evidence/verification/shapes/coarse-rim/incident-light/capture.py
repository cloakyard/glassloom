"""Capture the dark 1× reflection and precision probes in one Chromium session."""
from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]


def probe(source):
    # Preserve the red channel just before output quantization. Pack the
    # integer part and two fractional parts into the existing RGB8 target.
    encode = """
fn probe(value: vec4f) -> vec4f {
    let k = saturate(value.r) * 255.0;
    let p = fract(k) * 256.0;
    return vec4f(floor(k) / 255.0, floor(p) / 255.0, fract(p), 1.0);
}
"""
    source = source.replace("@fragment fn fragment(", encode + "@fragment fn fragment(")
    source = source.replace("if distance > 0.5 { return under; }",
                            "if distance > 0.5 { return probe(under); }")
    finish = "active_finish(under, lit, finish_distance, facing, regular_mix, frosted_mix, coverage)"
    assert source.count(finish) == 1
    return source.replace(finish, f"probe({finish})")


def capture(out):
    package = Path(os.environ["GLASSLOOM_WEB_PACKAGE"]).resolve()
    source, = package.glob("glassloom-*/glass-*.wgsl")
    assert sha256(source.read_bytes()).hexdigest() == "3f159e38a5e2b1338655f3a6bb317be113b431f253035baf5bde1cee115ff61c"
    out.mkdir(parents=True, exist_ok=False)
    candidate = out / "candidate.wgsl"
    shutil.copyfile(source, candidate)
    shutil.copyfile(HERE.parent / "capture.mjs", out / "capture.mjs")
    for patch in (HERE.parent / "shoulder/trial.patch", HERE / "reflection.patch"):
        subprocess.run(["patch", "-s", "-p1", "-i", patch], cwd=out, check=True)
    for name, shader in (("base", source), ("candidate", candidate)):
        (out / f"{name}-probe.wgsl").write_text(probe(shader.read_text()))
    subprocess.run(["node", out / "capture.mjs", out], cwd=ROOT, check=True,
                   env={**os.environ, "GLASSLOOM_WEB_PACKAGE": str(package)})


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable Python assertions")
    capture(Path(sys.argv[1]).resolve())
