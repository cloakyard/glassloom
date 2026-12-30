#!/usr/bin/env python3
"""Restore selected historical comparisons without adding them to the Git index."""
import argparse
import filecmp
import json
from pathlib import Path
from shutil import copyfileobj
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
REVISION = json.loads((ROOT / "docs/studies.json").read_text())["revision"]
REMOTE = "https://github.com/cloakyard/glassloom.git"


def restore(paths, *, fetch=False, root=ROOT):
    if not paths or any(not p.startswith("evidence/") or ".." in p.split("/") or "\\" in p for p in paths):
        raise ValueError("Specify one or more paths under evidence/")
    root = root.resolve()
    with TemporaryDirectory() as tmp:
        scratch = Path(tmp)
        # Never switch branches, change the index or add a remote in the working checkout.
        def git(*args):
            subprocess.run(["git", *args], cwd=scratch, check=True)

        git("init", "-q")
        if subprocess.run(["git", "cat-file", "-e", REVISION], cwd=root, stderr=subprocess.DEVNULL).returncode == 0:
            objects = subprocess.check_output(["git", "rev-parse", "--git-path", "objects"],
                                              cwd=root, text=True).strip()
            (scratch / ".git/objects/info/alternates").write_text(str((root / objects).resolve()) + "\n")
        elif fetch:
            git("remote", "add", "origin", REMOTE)
            git("fetch", "--quiet", "--no-tags", "--depth=1", "--filter=blob:none", "origin", REVISION)
        else:
            raise ValueError("Historical revision unavailable locally. Add --fetch to load selected inputs from GitHub.")
        # Git's default * crosses directory boundaries. Request only the named levels.
        specs = [":(glob)" + p + ("**" if p.endswith("/") else "") if any(c in p for c in "*?[")
                 else p for p in paths]
        git("restore", "--source", REVISION, "--worktree", "--", *specs)
        pending = []
        for src in (scratch / "evidence").rglob("*"):
            if src.is_dir():
                continue
            dst = root / src.relative_to(scratch)
            if src.is_symlink() or dst.resolve() != dst:
                raise ValueError(f"Refusing symlink at {dst}")
            if not dst.exists():
                pending.append((src, dst))
            elif not dst.is_file() or not filecmp.cmp(src, dst, shallow=False):
                raise ValueError(f"Refusing to overwrite {dst}")
        for src, dst in pending:
            dst.parent.mkdir(parents=True, exist_ok=True)
            with src.open("rb") as source, dst.open("xb") as output:
                copyfileobj(source, output)
            if src.stat().st_mode & 0o100:
                dst.chmod(0o755)
        return len(pending)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", help="files or directories under evidence/ (quote Git wildcards)")
    parser.add_argument("--fetch", action="store_true", help="allow a temporary filtered fetch for a shallow checkout")
    args = parser.parse_args()
    try:
        count = restore(args.paths, fetch=args.fetch)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Restored {count} files from {REVISION[:9]} under ignored evidence/.")
