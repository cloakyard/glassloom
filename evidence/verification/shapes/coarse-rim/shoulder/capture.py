"""Apply a diagnostic WGSL and backdrop patch to scratch copies of the original board."""
from hashlib import sha256
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
package = Path(os.environ["GLASSLOOM_WEB_PACKAGE"])
source, = package.glob("glassloom-*/glass-*.wgsl")
assert sha256(source.read_bytes()).hexdigest() == "3f159e38a5e2b1338655f3a6bb317be113b431f253035baf5bde1cee115ff61c"

out = Path(sys.argv[1]).resolve()
out.mkdir(parents=True, exist_ok=False)
shader = out / "candidate.wgsl"
shutil.copyfile(source, shader)
shutil.copyfile(HERE.parent / "capture.mjs", out / "capture.mjs")
subprocess.run(["patch", "-s", "-p1", "-i", HERE / "trial.patch"], cwd=out, check=True)
generate = runpy.run_path(str(ROOT / "scripts/webgl-shader.py"))["generate"]
generate.__globals__["SOURCE"] = shader
(out / "candidate.mjs").write_text(generate())
subprocess.run(["node", out / "capture.mjs", out], cwd=ROOT, check=True,
               env={**os.environ, "GLASSLOOM_WEB_PACKAGE": str(package.resolve())})
