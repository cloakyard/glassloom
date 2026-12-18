"""Save lossless Metal deltas only after checking the full readback."""
import json
from pathlib import Path
import shutil

import numpy as np
from PIL import Image

from toolbar_layers import replay_layers

BASE = Path(__file__).resolve().parents[1] / "evidence/macos/metal-motion"
REFLECTION = BASE / "reflection"
THEMES = ("light", "dark")


def read(path):
    with Image.open(path) as image:
        assert image.mode == "RGB", path
        return np.asarray(image)


def restore(folder, capture, archive):
    # Keep a lossless change from the previous archive for each readback.
    # Reconstruct the CI directory so both runs pass through the same graders.
    if capture:
        # Group optics should leave standalone buttons untouched. Check the
        # full set before discarding the redundant copies from the new run.
        for theme in THEMES:
            for scene in ("brick", "camera", "stripes"):
                path = Path(theme) / (scene + ".png")
                np.testing.assert_array_equal(read(BASE/path), read(capture/path), err_msg=str(path))
        for filename in ("environment.json", "layers.json", "toolbar.json", "shadow.json", "stripes.json"):
            shutil.copyfile(capture/filename, archive/filename)
    for filename in ("toolbar.json", "shadow.json"):
        shutil.copyfile(archive/filename, folder/filename)
    for theme in THEMES:
        (folder/theme).mkdir()
        if capture:
            (archive/theme).mkdir(exist_ok=True)
        for path in (BASE/theme).glob("*.webp"):
            old = read(path)
            delta = archive / theme / (path.stem + "-xor.webp")
            if capture:
                new = read(capture/theme/path.name)
                assert new.shape == old.shape
                Image.fromarray(old ^ new).save(delta, lossless=True)
            changes = read(delta)
            assert changes.shape == old.shape, delta
            pixels = old ^ changes
            if capture:
                np.testing.assert_array_equal(pixels, new)
            Image.fromarray(pixels).save(folder/theme/path.name, lossless=True, method=0)


def verify_layers(folder, results):
    actual = {theme: replay_layers(theme, folder=folder/theme) for theme in THEMES}
    assert actual == json.loads(results.read_text())
    return actual


def publish(staged, target):
    for path in staged.rglob("*"):
        if path.is_file():
            dest = target/path.relative_to(staged)
            dest.parent.mkdir(parents=True, exist_ok=True)
            path.replace(dest)
