"""Replay a moving backdrop through the full Web shader and its controls variant."""
import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from PIL import Image

from button_optics import LAST, ROOT, verify
from glass_replay import button_fixture, button_scene


def capture(work, output, apple):
    inputs = []
    for theme in ("light", "dark"):
        dark = theme == "dark"
        for scene, last in LAST.items():
            source = button_scene(scene)
            for offset in range(last + 1):
                image, params, crop = button_fixture(source, offset, dark)
                name = f"{theme}-{scene}-{offset}"
                image.save(work / (name + "-source.png"), compress_level=1)
                w, h = params["button_size"]
                scale = params["scale"]
                lens = dict(x=params["cx"]/scale - w/2, y=params["cy"]/scale - h/2,
                            width=w, height=h, radius=h/2, scale=scale, dark=dark,
                            role="button", strength=params["strength"])
                inputs.append(dict(id=name, crop=crop, lens=lens))
    (work / "inputs.json").write_text(json.dumps(inputs))
    for backend in ("webgpu", "webgl"):
        flags = ["--webgl"] if backend == "webgl" else []
        if apple:
            flags.append("--apple-gpu")
        subprocess.run(["node", ROOT / "site/scripts/capture-web-glass.mjs", work, *flags], check=True)
        folder = output / backend
        for theme in ("light", "dark"):
            (folder / theme).mkdir(parents=True, exist_ok=True)
            for scene, last in LAST.items():
                grid = Image.new("RGB", (2240, (last//10 + 1)*80))
                for offset in range(last + 1):
                    path = work / f"{theme}-{scene}-{offset}.png"
                    with Image.open(path) as tile:
                        assert tile.size == (224, 80)
                        grid.paste(tile, (224*(offset%10), 80*(offset//10)))
                    path.unlink()  # Missing WebGL frames must never reuse WebGPU output.
                grid.save(folder / theme / (scene + ".png"), compress_level=1)
        (folder / "browser.json").write_bytes((work / "browser.json").read_bytes())
        verify(folder, check_recorded=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="folder for both browser replays")
    parser.add_argument("--apple-gpu", action="store_true", help="require a hardware Metal adapter")
    args = parser.parse_args()
    with TemporaryDirectory() as scratch:
        capture(Path(scratch), args.output, args.apple_gpu)
