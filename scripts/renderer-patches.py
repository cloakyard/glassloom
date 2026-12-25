"""Apply an ordered patch stack to a fresh or previously prepared renderer."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


# Separate patch arguments preserve ordering when several layers edit the
# same lines. git apply checks all supplied context and keeps line endings.
APPLY = ["git", "-c", "core.autocrlf=false", "apply", "--unidiff-zero", "--whitespace=nowarn"]


def undo_installed(stage, patches, reset):
    reverse = [*APPLY, "--reverse"]
    if not subprocess.run([*reverse, *reversed(patches)], cwd=stage, capture_output=True).returncode:
        return
    # An older checkout can lack any of the layers. A failed batch may have
    # already undone several files, so start again from the untouched tree.
    reset()
    for patch in reversed(patches):
        if not subprocess.run([*reverse, "--check", patch], cwd=stage, capture_output=True).returncode:
            subprocess.run([*reverse, patch], cwd=stage, check=True)


def prepare(tree, patches, pristine=False):
    paths = sorted({line[6:] for patch in patches for line in patch.read_text(encoding="utf-8").splitlines()
                    if line.startswith("+++ b/")})
    with tempfile.TemporaryDirectory(dir=tree.parent) as temp:
        stage = Path(temp)
        subprocess.run(["git", "init", "-q"], cwd=stage, check=True)
        def reset():
            for path in paths:
                (stage / path).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(tree / path, stage / path)

        reset()
        if not pristine:
            undo_installed(stage, patches, reset)
        subprocess.run([*APPLY, *patches], cwd=stage, check=True)
        for path in paths:
            if (stage / path).read_bytes() != (tree / path).read_bytes():
                os.replace(stage / path, tree / path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pristine", action="store_true")
    parser.add_argument("tree", type=Path)
    parser.add_argument("patches", nargs="+", type=Path)
    args = parser.parse_args()
    prepare(args.tree, [p.resolve() for p in args.patches], args.pristine)
