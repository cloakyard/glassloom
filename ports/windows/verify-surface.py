"""Grade the stripe sampled through the live Clear capsule before and after resizing."""
import argparse
import json
import math
from pathlib import Path
import re

import numpy as np
from PIL import Image


def adapter_name(path, require_hardware):
    log = (path / "app.log").read_text(encoding="utf-8")
    specs, = [line for line in log.splitlines() if "GPUI adapter: Some(" in line]
    match = re.search(r'device_name: "([^"]+)"', specs)
    if not match:
        raise ValueError(f"Missing adapter name in {path}")
    name = match[1]
    # The hosted Microsoft Basic Render Driver reports is_software_emulated=false.
    if require_hardware and ("is_software_emulated: false" not in specs or
                             re.search(r"Microsoft Basic|WARP|software|virtual|VirtIO|VMware|SwiftShader|"
                                       r"llvmpipe|remote display|^unknown$", name, re.I)):
        raise ValueError(f"Hardware adapter required, got {name}")
    return name


def measure(directory, *, require_hardware=False):
    result = {}
    variants = {}
    conditions = None
    for variant in ("glass", "opaque"):
        path = directory / variant
        adapter = adapter_name(path, require_hardware)
        states = json.loads((path / "observations.json").read_text())["states"]
        assert [s["state"] for s in states] == ["initial", "larger", "restored"]
        assert len({s["window"] for s in states}) == 1
        dpi = states[0]["dpi"]
        if conditions is None:
            conditions = adapter, dpi
        if conditions != (adapter, dpi) or not dpi or any(s["dpi"] != dpi for s in states):
            raise ValueError("Changed adapter or DPI during the comparison")
        scale = dpi / 96
        # Sample only pixels fully inside each logical stripe. The resize
        # command, unlike the example's layout, uses physical window pixels.
        def span(left, right):
            return slice(math.ceil(left * scale), math.floor(right * scale))

        bounds = (slice(math.floor(45 * scale), math.ceil(121 * scale)),
                  slice(math.floor(65 * scale), math.ceil(285 * scale)))
        frames = {}
        for s in states:
            assert s["title"] == "Glassloom Surface" and s["windows"] == 1
            with Image.open(path / (s["state"] + ".png")) as im:
                assert list(im.size) == s["size"]
                frames[s["state"]] = np.array(im.convert("RGB"))
        h, w, _ = frames["initial"].shape
        assert abs(w - 370 * scale) <= 1 and abs(h - 180 * scale) <= 1, (w, h, dpi)
        assert frames["larger"].shape == (h + 40, w + 80, 3)
        assert frames["restored"].shape == (h, w, 3)
        for frame in frames.values():
            assert np.all(frame[round(15 * scale), span(130, 160)] == [246, 185, 138])
            assert np.all(frame[round(15 * scale), span(70, 100)] == [114, 186, 177])
            assert np.array_equal(frame[bounds], frames["initial"][bounds])
        variants[variant] = frames
    for state, glass in variants["glass"].items():
        opaque = variants["opaque"][state]
        assert glass.shape == opaque.shape
        changed = np.any(glass != opaque, axis=2)
        assert changed.sum() == changed[bounds].sum(), f"Glass escaped the capsule bounds in {state}"
    glass, opaque = (frames["initial"] for frames in variants.values())
    # Sample above the text, well inside the capsule, on either side of the stripe edge.
    outside_stripe, inside_stripe = span(105, 120), span(140, 150)
    def stripe(frame):
        samples = [np.median(frame[span(66, 72), cols], axis=(0, 1)) for cols in (outside_stripe, inside_stripe)]
        return [rgb.astype(int).tolist() for rgb in samples]
    for name, frames in variants.items():
        result[name] = stripe(frames["initial"])
    assert result["opaque"][0] == result["opaque"][1], result
    assert max(abs(a-b) for a, b in zip(*result["glass"])) > 30, result
    result["size_px"] = [glass.shape[1], glass.shape[0]]
    result["changed_capsule_pixels"] = int(np.any(glass[bounds] != opaque[bounds], axis=2).sum())
    assert result["changed_capsule_pixels"] > 8000 * scale**2, result
    result.update(dpi=dpi, adapter=adapter)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    parser.add_argument("--require-hardware", action="store_true",
                        help="Reject known software, virtual and unreported adapters")
    args = parser.parse_args()
    result = measure(args.directory, require_hardware=args.require_hardware)
    path = args.directory / "results.json"
    if args.check_recorded:
        assert result == json.loads(path.read_text())
    else:
        path.write_text(json.dumps(result, indent=2) + "\n")
    print(result)
