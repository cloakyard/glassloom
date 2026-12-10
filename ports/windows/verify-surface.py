"""Grade the stripe sampled through the live Clear capsule before and after resizing."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image


def measure(directory):
    result = {}
    variants = {}
    for variant in ("glass", "opaque"):
        path = directory / variant
        adapter = (path / "app.log").read_text()
        assert "GPUI adapter: Some(" in adapter, adapter
        states = json.loads((path / "observations.json").read_text())["states"]
        assert [s["state"] for s in states] == ["initial", "larger", "restored"]
        assert len({s["window"] for s in states}) == 1
        frames = {}
        for s in states:
            assert s["title"] == "Glassloom Surface" and s["windows"] == 1 and s["dpi"] == 96
            with Image.open(path / (s["state"] + ".png")) as im:
                assert list(im.size) == s["size"]
                frames[s["state"]] = np.array(im.convert("RGB"))
        h, w, _ = frames["initial"].shape
        assert frames["larger"].shape == (h + 40, w + 80, 3)
        assert frames["restored"].shape == (h, w, 3)
        for frame in frames.values():
            assert np.all(frame[15, 130:160] == [246, 185, 138])
            assert np.all(frame[15, 70:100] == [114, 186, 177])
            assert np.array_equal(frame[45:121, 65:285], frames["initial"][45:121, 65:285])
        variants[variant] = frames["initial"]
    glass, opaque = variants["glass"], variants["opaque"]
    assert glass.shape == opaque.shape and np.array_equal(glass[:40], opaque[:40])
    # Sample above the text, well inside the capsule, on either side of the stripe edge.
    outside_stripe, inside_stripe = (slice(105, 120), slice(140, 150))
    def stripe(frame):
        samples = [np.median(frame[66:72, cols], axis=(0, 1)) for cols in (outside_stripe, inside_stripe)]
        return [rgb.astype(int).tolist() for rgb in samples]
    for name, frame in variants.items():
        result[name] = stripe(frame)
    assert result["opaque"][0] == result["opaque"][1], result
    assert max(abs(a-b) for a, b in zip(*result["glass"])) > 30, result
    result["size_px"] = [glass.shape[1], glass.shape[0]]
    result["changed_capsule_pixels"] = int(np.any(glass[45:121, 65:285] != opaque[45:121, 65:285], axis=2).sum())
    assert result["changed_capsule_pixels"] > 8000, result
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    result = measure(args.directory)
    path = args.directory / "results.json"
    if args.check_recorded:
        assert result == json.loads(path.read_text())
    else:
        path.write_text(json.dumps(result, indent=2) + "\n")
    print(result)
