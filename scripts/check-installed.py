"""Compare the active build environment with repository pins, entirely offline."""
from importlib import metadata
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from container_pins import DOCKERFILES, container_pins
from shaders import NAGA_VERSION

ROOT = Path(__file__).resolve().parents[1]


def command_version(name):
    # Resolve PATHEXT on Windows, where npm ships as npm.cmd.
    binary = shutil.which(name)
    if binary is None:
        raise ValueError(f"Missing {name}. Check PATH.")
    env = dict(os.environ, RUSTUP_AUTO_INSTALL="0", npm_config_offline="true",
               npm_config_update_notifier="false")
    try:
        out = subprocess.check_output([binary, "--version"], text=True, env=env, timeout=10).strip()
    except (OSError, subprocess.SubprocessError) as error:
        raise ValueError(f"Cannot run {name} --version. Check PATH. {error}") from error
    if name in ("rustc", "cargo"):
        out = out.removeprefix(name + " ").partition(" ")[0]
    return out.removeprefix("v") if name == "node" else out


def check_tools(root):
    manager = json.loads((root / "site/package.json").read_text())["packageManager"]
    if not manager.startswith("npm@"):
        raise ValueError("Expected an npm version in site/package.json")
    tools = {"node": (root / "site/.node-version").read_text().strip(),
             "npm": manager.removeprefix("npm@"), "naga": NAGA_VERSION}
    packages = {}
    for path in DOCKERFILES:
        for kind, name, version, _ in container_pins(path, (root / path).read_text()):
            if kind == "rust":
                tools.update(rustc=version, cargo=version)
            elif kind == "pip":
                packages[name] = version
    for name, expected in tools.items():
        actual = command_version(name)
        if actual != expected:
            raise ValueError(f"Found {name} {actual}. Select {name} {expected} on PATH.")
        print(f"{name} {actual}")
    for name, expected in packages.items():
        try:
            actual = metadata.version(name)
        except metadata.PackageNotFoundError:
            actual = "missing"
        if actual != expected:
            raise ValueError(f"{name} {actual}. Install {name}=={expected} for {sys.executable}.")
        print(f"{name} {actual}")


def check_modules(folder):
    folder = folder.resolve()
    manifest = json.loads((folder / "package.json").read_bytes())
    packages = json.loads((folder / "package-lock.json").read_bytes())["packages"]
    required = set()
    for group in ("dependencies", "devDependencies"):
        if manifest.get(group, {}) != packages[""].get(group, {}):
            raise ValueError(f"Refresh package-lock.json to match package.json {group}")
        required.update("node_modules/" + name for name in manifest.get(group, {}))
    required.difference_update("node_modules/" + name for name in manifest.get("optionalDependencies", {}))
    if missing := required.difference(packages):
        raise ValueError(f"Missing direct dependency in package-lock.json: {min(missing)}")
    modules = folder / "node_modules"
    if not modules.is_dir():
        raise ValueError("Missing node_modules")

    checked = skipped = 0
    for key, row in packages.items():
        if not key:
            continue
        # npm records nested installs relative to the project. Validate the
        # lock key before following it and confine symlinks to this install.
        if not re.fullmatch(r"(?:node_modules/(?:@[\w.-]+/)?[\w-][\w.-]*/)+", key + "/"):
            raise ValueError(f"Invalid package path {key!r}")
        path = folder / key / "package.json"
        if not path.resolve().is_relative_to(modules):
            raise ValueError(f"Package path escapes node_modules: {key!r}")
        if row.get("optional") and key not in required and not path.parent.exists():
            skipped += 1
            continue
        if not path.is_file():
            raise ValueError(f"Missing {key}/package.json")
        actual = json.loads(path.read_bytes()).get("version")
        if not actual or actual != row["version"]:
            raise ValueError(f"{key} installed {actual}, expected {row['version']}")
        checked += 1
    return checked, skipped


def main(root=ROOT):
    try:
        print(f"Python {sys.version.split()[0]} ({sys.executable})")
        check_tools(root)
        for project in ("site", "scripts/webgpu"):
            try:
                checked, skipped = check_modules(root / project)
            except (OSError, ValueError, KeyError) as error:
                raise ValueError(f"{project}  {error}. Check the lockfile and run npm --prefix {project} ci.") from error
            print(f"{project}  {checked} installed packages match, {skipped} optional packages absent")
    except (OSError, ValueError, KeyError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
