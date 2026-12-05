"""Apply an ordered patch stack to a fresh or previously prepared renderer."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def apply(directory, patch, reverse=False):
    with patch.open("rb") as stream:
        args = ["patch", "-s", "-f", "-F0", "-p1"]
        if reverse:
            args.append("-R")
            if subprocess.run(args + ["--dry-run"], cwd=directory, stdin=stream,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
                return False
            stream.seek(0)
        subprocess.run(args, cwd=directory, stdin=stream, check=True)
    return True


def prepare(tree, patches):
    paths = sorted({line[6:] for patch in patches for line in patch.read_text().splitlines()
                    if line.startswith("+++ b/")})
    with tempfile.TemporaryDirectory(dir=tree.parent) as temp:
        stage = Path(temp)
        for path in paths:
            (stage / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(tree / path, stage / path)
        # Remove installed patches from the scratch copy in reverse dependency order.
        for patch in reversed(patches):
            apply(stage, patch, reverse=True)
        for patch in patches:
            apply(stage, patch)
        for path in paths:
            if (stage / path).read_bytes() != (tree / path).read_bytes():
                os.replace(stage / path, tree / path)


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), [Path(p).resolve() for p in sys.argv[2:]])
