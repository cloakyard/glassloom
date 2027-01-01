"""Refresh the generated renderer atomically after all patches apply."""
import os
from pathlib import Path
import runpy
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    sdk = runpy.run_path(str(ROOT / "scripts/check-gpui"))
    deps = Path(os.environ.get("GLASS_DEPS_DIR", ROOT / ".deps")).absolute()
    deps.mkdir(parents=True, exist_ok=True)
    installed = deps / "gpui"
    if installed.is_symlink() or (installed.exists() and not any(
            (installed / marker).is_file() for marker in (".liquid-glass-revision", ".cargo_vcs_info.json"))):
        raise SystemExit(f"Expected a generated GPUI dependency at {installed}")
    with tempfile.TemporaryDirectory(dir=deps) as folder:
        work = Path(folder)
        tree = sdk["prepare"](work, sdk["GPUI_VERSION"], metal=sys.platform == "darwin")
        new = work / "next"
        sdk["export_workspace"](tree, new)
        # GPUI's core and Apple backend tests embed these font fixtures.
        # They are absent from the installer and registry packages.
        for family in ("ibm-plex-sans", "lilex"):
            fonts = Path("assets/fonts") / family
            (new / fonts).parent.mkdir(parents=True, exist_ok=True)
            (tree / fonts).rename(new / fonts)
        old = work / "previous"
        if installed.exists():
            installed.rename(old)
        try:
            new.rename(installed)
        except OSError:
            if old.exists():
                old.rename(installed)
            raise
    print(f"Prepared GPUI {sdk['GPUI_VERSION']} at {installed}")


if __name__ == "__main__":
    main()
