"""Read foreground window histories and compare saved desktop recording reports."""
import argparse
import io
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def step_list(study):
    path = ROOT / "ports" / f"{study}.steps"
    return [line.split(":")[0] for line in path.read_text(encoding="utf-8").splitlines()]


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def rgb(path):
    # Accessibility-only recordings run without the image toolchain.
    import numpy as np
    from PIL import Image, ImageCms

    with Image.open(path) as image:
        out = image.convert("RGB")
        if "icc_profile" in image.info:
            profile = ImageCms.getOpenProfile(io.BytesIO(image.info["icc_profile"]))
            out = ImageCms.profileToProfile(out, profile, ImageCms.createProfile("sRGB"))
        return np.asarray(out)


class ClientFrames:
    """Read the sRGB client area at the capture's native resolution."""

    def __init__(self, folder, host, scale=None, *, conditions=None):
        self.folder = folder
        self.conditions = None
        self.macos = None
        self.top = 0
        if host == "mac":
            self.conditions = load(folder / "conditions.json") if conditions is None else conditions
            start = self.conditions["start.png"]
            backing = start["scale"]
            assert type(backing) is int and backing in (1, 2), start
            assert scale is None or scale == backing, (scale, backing)
            scale = backing
            version = re.search(r"\b(\d+)\.", start["os"])
            assert version, start
            self.macos = int(version[1])
            # Title chrome changed by one point in the macOS 27 captures.
            # Derive it from the host, never from a possibly clipped image.
            title_heights = {26: 32, 27: 33}
            assert self.macos in title_heights, ("Unmeasured title bar", start["os"])
            self.top = title_heights[self.macos] * scale
        assert scale is not None and scale > 0, scale
        self.scale = scale

    def read(self, step, width, height):
        name = step + ".png"
        if self.conditions is not None:
            info = self.conditions[name]
            assert info["scale"] == self.scale and info["os"] == self.conditions["start.png"]["os"], (step, info)
            assert info["applicationActive"] and info["keyWindow"], (step, info)
        frame = rgb(self.folder / name)[self.top:]
        assert frame.shape == (height * self.scale, width * self.scale, 3), (step, frame.shape)
        return frame


def mac_windows(folder):
    lines = (folder / "windows.tsv").read_text(encoding="utf-8").splitlines()
    return [dict(state=step, title=title, windows=int(count), window=wid)
            for step, title, count, wid in (line.split("\t") for line in lines)]


def changes_at(steps, step, *changes):
    """Look up the most recent expected change, independently of the app."""
    for start, value in reversed(changes):
        if steps.index(step) >= steps.index(start):
            return value
    raise ValueError(step)


def read_rows(folder, host, steps):
    conditions = {}
    if host == "mac":
        conditions = load(folder/"conditions.json")
        rows = mac_windows(folder)
    else:
        data = load(folder/"observations.json")
        rows = data["states"] if host == "windows" else data
    assert [r["state"] for r in rows] == steps
    assert len({r["window"] for r in rows}) == 1
    return rows, conditions


def run(archive, verify):
    parser = argparse.ArgumentParser(description=f"Grade the {archive.name} recordings.")
    args = parser.add_mutually_exclusive_group()
    args.add_argument("--linux", type=Path)
    args.add_argument("--desktop", type=Path)
    args.add_argument("--write", action="store_true")
    opt = parser.parse_args()
    if opt.linux:
        verify(opt.linux, "linux")
    elif opt.desktop:
        mac = any((opt.desktop/f).exists() for f in ("conditions.json", "keyboard-navigation.txt"))
        verify(opt.desktop, "mac" if mac else "windows")
    else:
        for name in ("linux", "windows", "mac"):
            folder = archive / name
            data = verify(folder, name)
            summary = folder / "results.json"
            if opt.write:
                summary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            else:
                assert data == load(summary), name
