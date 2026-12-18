"""Measure the first visible Windows panel with identical source and different bytecode preparation."""
import argparse
from contextlib import nullcontext
import json
import os
from pathlib import Path
import time
from unittest.mock import patch

from PIL import Image, ImageChops

from appearance import dark_apps
from desktop import desktop
from window_pixels import client_image, missing_client_band


# Observed 96 DPI root bounds for menu --submenus. Exclude the trigger, its
# focus ring, the result label and all areas outside the root panel.
PANEL = (91, 105, 213, 270)
TITLE = "Glass menu"


def changed(image, rest):
    delta = ImageChops.difference(image.crop(PANEL), rest.crop(PANEL))
    return sum(delta.convert("L").histogram()[12:])


def observe_open(hwnd, pointer, folder, name, rest):
    pointer(hwnd, 138, 90, 0)
    origin = time.perf_counter_ns()

    def elapsed():
        return (time.perf_counter_ns() - origin) // 1000

    try:
        pointer(hwnd, 138, 90, 2, settle=False)
    finally:
        pointer(hwnd, 138, 90, 4, settle=False)
    sent = elapsed()
    samples = []
    while elapsed() < 10_000_000:
        start = elapsed()
        image = client_image(hwnd, *rest.size)
        end = elapsed()
        pixels = None if missing_client_band(image) else changed(image, rest)
        samples.append([start, end, pixels])
        if pixels is not None and pixels > 250:
            image.save(folder / f"{name}-first.png")
            return dict(input_us=sent, samples=samples)
        time.sleep(.016)
    raise RuntimeError(f"Missing panel after {name} in {folder}: {samples[-3:]}")


def exercise(binary, folder, mode):
    with patch.dict(os.environ, GLASSLOOM_D3D11_PROBE=mode), desktop(
        binary, folder, arguments=("--submenus",)
    ) as (capture, key, _, pointer, resize):
        hwnd = capture("rest", TITLE, 1)
        with Image.open(folder / "rest.png") as image:
            rest = image.convert("RGB")
        assert rest.size == (640, 340)
        times = {}
        for name in ("cold", "warm"):
            times[name] = observe_open(hwnd, pointer, folder, name, rest)
            assert capture(name, TITLE, 1) == hwnd
            if name == "cold":
                key(hwnd, 0x1B)
                assert capture("closed", TITLE, 1) == hwnd
                with Image.open(folder / "closed.png") as closed:
                    assert changed(closed.convert("RGB"), rest) == 0
        resize(hwnd, 32, 24)
        assert capture("resized", TITLE, 1) == hwnd
        (folder / "timing.json").write_text(json.dumps(times, indent=2) + "\n")
    trace = [line for line in (folder / "app.log").read_text().splitlines()
             if line.startswith("glass-d3d11 ")]
    assert trace and all(f"embedded={str(mode == 'embedded').lower()} " in line for line in trace), trace
    print(folder, {k: v["samples"][-1][1] for k, v in times.items()}, trace, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    for theme in ("light", "dark"):
        with dark_apps() if theme == "dark" else nullcontext():
            for i in range(4):
                order = ("runtime", "embedded") if i % 2 == 0 else ("embedded", "runtime")
                for j, mode in enumerate(order):
                    exercise(args.binary, args.folder / theme / f"{i+1}-{j+1}-{mode}", mode)
