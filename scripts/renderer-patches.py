"""Apply an ordered patch stack to a fresh or previously prepared renderer."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def apply(directory, patch, reverse=False):
    if sys.platform != "darwin":
        # GNU patch rejects interior hunks with uneven leading/trailing context at -F0.
        # git apply checks all supplied context and keeps the source line endings.
        args = ["git", "-c", "core.autocrlf=false", "apply", "--unidiff-zero", "--whitespace=nowarn"]
        if reverse:
            args.append("--reverse")
            if subprocess.run([*args, "--check", str(patch)], cwd=directory, capture_output=True).returncode:
                return False
        subprocess.run([*args, str(patch)], cwd=directory, check=True)
        return True
    with patch.open("rb") as stream:
        args = ["patch", "-s", "-f", "-F0", "-p1"]
        if reverse:
            args.append("-R")
            if subprocess.run(args + ["--dry-run"], cwd=directory, stdin=stream,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
                return False
            stream.seek(0)
        if subprocess.run(args, cwd=directory, stdin=stream).returncode:
            raise RuntimeError(f"Failed to apply {patch.name}")
    return True


def prepare(tree, patches, pristine=False):
    paths = sorted({line[6:] for patch in patches for line in patch.read_text().splitlines()
                    if line.startswith("+++ b/")})
    with tempfile.TemporaryDirectory(dir=tree.parent) as temp:
        stage = Path(temp)
        if sys.platform != "darwin":
            subprocess.run(["git", "init", "-q"], cwd=stage, check=True)
        for path in paths:
            (stage / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(tree / path, stage / path)
        # Remove installed patches from the scratch copy in reverse dependency order.
        if not pristine:
            for patch in reversed(patches):
                apply(stage, patch, reverse=True)
        for patch in patches:
            apply(stage, patch)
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
