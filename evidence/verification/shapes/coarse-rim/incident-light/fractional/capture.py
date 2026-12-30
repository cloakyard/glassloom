"""Replay the archived incident-light trial against moving 1× lenses."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[5]
CHART = HERE.parent.parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    out = parser.parse_args().out.resolve()
    package = Path(os.environ["GLASSLOOM_WEB_PACKAGE"]).resolve()
    shader, = package.glob("glassloom-*/glass-*.wgsl")
    out.mkdir(parents=True)
    shutil.copyfile(shader, out / "candidate.wgsl")
    shutil.copyfile(CHART / "capture.mjs", out / "capture.mjs")
    # Preserve the earlier trial's exact shader edits. Its backdrop sweep
    # and precision probe are unrelated to moving the lenses.
    for change in (CHART / "shoulder/trial.patch", HERE.parent / "reflection.patch"):
        payload = change.read_text()
        start = payload.index("--- a/candidate.wgsl")
        diff = payload[start:].split("\n--- a/", 1)[0].rstrip("\n") + "\n"
        subprocess.run(["patch", "-p1", "-F", "0"], input=diff, text=True, cwd=out, check=True)
    # Isolate the two archived edits on opposite sides of the shadow pass.
    base = shader.read_text()
    trial = (out / "candidate.wgsl").read_text()
    seam = "        under = mix(original, vec4f(0, 0, 0, 1), shadow);"
    for name, left, right in (("shadow", trial, base), ("reflection", base, trial)):
        isolated = left.split(seam, 1)[0] + seam + right.split(seam, 1)[1]
        if isolated in (base, trial):
            raise ValueError("Failed to separate shader edits")
        (out / f"{name}.wgsl").write_text(isolated)
    subprocess.run(["patch", "-p1", "-F", "0", "-i", HERE / "move.patch"], cwd=out, check=True)
    subprocess.run(["node", out / "capture.mjs", out], cwd=ROOT, check=True,
                   env={**os.environ, "GLASSLOOM_WEB_PACKAGE": str(package)})


if __name__ == "__main__":
    main()
