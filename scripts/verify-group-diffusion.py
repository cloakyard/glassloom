"""Reconstruct the Metal comparison and check both portable shader reports."""
import argparse
import json
import runpy
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from toolbar_archive import BASE, THEMES, publish, read, restore
from toolbar_diffusion import compare
from toolbar_layers import replay_layers
from toolbar_motion import comparison_strip

DEFAULT = BASE / "color"
ARCHIVE = BASE / "diffusion"
PORTABLE = BASE.parents[1] / "linux/calibration/diffusion"


def check_portable(theme):
    reports = []
    for language in ("wgsl", "hlsl"):
        data = json.loads((PORTABLE/f"{language}-{theme}.json").read_text())
        assert data.pop("language") == language.upper() and data["theme"] == theme
        assert data["adapter"] and data["backend"] == "Vulkan"
        for row in data["motion"].values():
            before, after = row["default"], row["diffusion"]
            for metric in ("rim", "rim_change", "highlight_change"):
                assert after[metric] < before[metric], (theme, language, metric)
            for metric in ("face", "face_change", "shadow", "shadow_change"):
                assert after[metric] == before[metric], (theme, language, metric)
        reports.append(data)
    assert reports[0] == reports[1], "Portable backends differ"


def workbench(capture=None):
    """Recover all 12 complete windows, then measure just the live groups."""
    layers = runpy.run_path(str(Path(__file__).with_name("verify-calibration-layers.py")))
    archive = PORTABLE/"workbench"
    with TemporaryDirectory(dir=PORTABLE if capture else None) as tmp:
        folder = Path(tmp) if capture else archive
        for display in ("x11", "wayland"):
            profile = folder/f"{display}.calibration"
            if capture:
                copyfile(capture/display/"profile.txt", profile)
            assert "group.edge.diffusion=1" in profile.read_text().splitlines()
        assert (folder/"x11.calibration").read_bytes() == (folder/"wayland.calibration").read_bytes()
        for theme in THEMES:
            anchors = layers["anchors"](layers["reference"](theme), "coffee", 0)
            base = None
            tiles = {}
            for display in ("x11", "wayland"):
                for state in ("on", "off", "restored"):
                    name = f"{theme}-{state}"
                    path = folder/(f"{theme}.webp" if base is None else f"{display}-{name}-xor.webp")
                    if capture:
                        window = layers["rgb"](capture/display/(name+".png"))
                        delta = window if base is None else window ^ base
                        Image.fromarray(delta).save(path, lossless=True)
                    frame = read(path) if base is None else read(path) ^ base
                    if capture:
                        np.testing.assert_array_equal(frame, window)
                    if base is None:
                        base = frame
                    live, _ = layers["extract"](frame, theme, anchors)
                    key = "off" if state == "off" else "on"
                    np.testing.assert_array_equal(live, tiles.setdefault(key, live), err_msg=f"{display} {name}")
            changed = (tiles["on"] != tiles["off"]).any(axis=-1).sum(axis=(1, 2))
            assert (changed > 500).all(), (theme, changed)
            print(f"{theme} diffusion, pixels changed per live tile on X11 and Wayland: {changed}")
        if capture:
            publish(folder, archive)


def verify(capture=None):
    with TemporaryDirectory(dir=BASE if capture else None) as tmp:
        earlier = Path(tmp)
        restore(earlier, None, DEFAULT)
        folder = earlier/"diffusion" if capture else ARCHIVE
        if capture:
            folder.mkdir()
            copyfile(capture/"environment.json", folder/"environment.json")
            copyfile(capture/"diffusion/results.json", folder/"results.json")
        report = json.loads((folder/"results.json").read_text())
        for theme in THEMES:
            check_portable(theme)
            if capture:
                # A changed quad layout must preserve the default profile on
                # buttons, groups, both orders, and the independent shadow.
                for path in (earlier/theme).glob("*.webp"):
                    np.testing.assert_array_equal(read(path), read(capture/theme/path.name), err_msg=path.name)
                for scene in ("camera", "stripes", "brick"):
                    path = Path(theme)/(scene+".png")
                    np.testing.assert_array_equal(read(BASE/path), read(capture/path), err_msg=str(path))
                (folder/theme).mkdir()
                for path in (capture/"diffusion"/theme).glob("*.webp"):
                    copyfile(path, folder/theme/path.name)
            for scene in ("photo", "text"):
                old = read(earlier/theme/(scene+".webp")).reshape(65, 128, 320, 3)
                delta = read(folder/theme/(scene+"-xor.webp")).reshape(old.shape)
                new = old ^ delta
                assert compare(old, new, scene, theme) == report[theme]["motion"][scene]
                strip = comparison_strip(theme, scene, old, new)
                target = folder/f"{theme}-{scene}.webp"
                if capture:
                    Image.fromarray(strip).save(target, lossless=True)
                np.testing.assert_array_equal(read(target), strip)
            assert replay_layers(theme, folder=folder/theme) == report[theme]["layers"]
            for rows in (report[theme], json.loads((PORTABLE/f"wgsl-{theme}.json").read_text())):
                assert set(rows["stripes"]) == {"texture", "texture-vertical"}
                for row in rows["stripes"].values():
                    assert row["bend_mae_pt"] < .31 and row["bend_max_pt"] < 3 and row["outer_2pt"]["mae_pt"] < .8
        if capture:
            publish(folder, ARCHIVE)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="Directory from scripts/replay-metal")
    parser.add_argument("--workbench", type=Path, help="Folder with x11 and wayland captures")
    args = parser.parse_args()
    workbench(args.workbench)
    verify(args.archive)
