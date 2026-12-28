"""Compare the offline player at its normal and diagnostic backing scales."""
import contextlib
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sys

import numpy as np
from PIL import Image, ImageOps

from compare import compare


def selection(trace, finish, size):
    # These stills precede both the first seek and the final Favorite tap.
    # A rotation can change the DOM viewport before a new layout is ready.
    scale = trace["displayScale"]
    boxes = {tuple(frame["lens"]) for frame in trace["frames"]
             if frame["finish"] == finish and not frame["open"] and not frame["favorite"]
             and frame["theme"] == ("dark" if finish == "Frosted" else "light")
             and (finish == "Clear" or float(frame["value"]) == 0)
             and frame["tab"] == "listen" and frame["live"] and not frame["tabLive"]
             and tuple(edge * scale for edge in frame["viewport"]) == size}
    assert len(boxes) == 1, (finish, boxes)
    return boxes.pop()


def measure(folder, traces, finish):
    match = compare(folder, finish)
    paths = [folder / f"{name}{finish}.png" for name in ("Orbit", "Single")]
    full, single = [ImageOps.exif_transpose(Image.open(path)) for path in paths]
    assert full.size == single.size and full.mode == single.mode == "RGB"
    for key in ("srgb", "icc_profile"):
        assert full.info.get(key) == single.info.get(key)
    scale = traces["contact"]["displayScale"]
    box = selection(traces["contact"], finish, full.size)
    assert box == selection(traces["single"], finish, single.size)
    # Orbit centres three equal slots with a four-point gutter. On a
    # spacious dock the optical plate trims its top and bottom gutters.
    # Only measure the layouts that satisfy these geometry constraints.
    x, y, w, h = box
    width, height = full.width / scale, full.height / scale
    assert abs((x - 4) * 2 + 3 * w + 8 - width) < .1
    gutter = 0 if width >= 700 and height > 560 else 4
    x, y, w, h = x - 4, y - gutter, round(3 * w) + 8, h + 2 * gutter
    left, top, right, bottom = (round(n * scale) for n in (x, y, x + w, y + h))
    assert 0 <= left < right <= full.width and 0 <= top < bottom <= full.height
    ys, xs = np.ogrid[top:bottom, left:right]
    dx = np.maximum(0, np.abs((xs + .5) / scale - x - w / 2) - (w - h) / 2)
    inset = h / 2 - np.hypot(dx, (ys + .5) / scale - y - h / 2)
    first, second = [np.array(im.crop((left, top, right, bottom)), dtype=np.int16)
                     for im in (full, single)]
    difference = np.abs(first - second)

    def metrics(mask):
        delta = difference[mask]
        return dict(pixels=len(delta), meanAbsoluteRGB=round(float(delta.mean()), 3),
                    p95MaxChannel=int(np.percentile(delta.max(axis=1), 95, method="higher")))

    return dict(artworkReadPair=match, singleSha256=sha256(paths[1].read_bytes()).hexdigest(),
                playingBox=box, plateBox=[x, y, w, h], outer2pt=metrics((inset >= 0) & (inset < 2)),
                interior=metrics(inset >= 2))


def inspect(folder):
    replay = Path(__file__).resolve().parents[4] / "reference/Orbit/WebKit/replay.py"
    with contextlib.redirect_stdout(sys.stderr):
        runpy.run_path(str(replay))["verify_pair"](folder, single_scale=True)
    result = json.loads((folder / "device.json").read_bytes())
    traces = {}
    for name in ("contact", "panel", "single"):
        raw = (folder / f"{name}.json").read_bytes()
        t = traces[name] = json.loads(raw)
        assert not any(t[key] for key in ("graphics", "reducedMotion", "contrast", "reducedTransparency"))
        result[name] = dict(sha256=sha256(raw).hexdigest(), displayScale=t["displayScale"],
                            requestedScale=t["scale"], readArtwork=t["readArtwork"],
                            renderer=t["frames"][-1]["renderer"], frames=len(t["frames"]),
                            startup=[size for size in t["sizes"] if size["time"] <= t["pixels"][0]["time"]],
                            pixels=t["pixels"], graphics=t["graphics"])
    result["stills"] = {name: measure(folder, traces, name) for name in ("Frosted", "Clear")}
    return result


if __name__ == "__main__":
    html, *folders = map(Path, sys.argv[1:])
    assert folders, "Supply Orbit.html and one or more simulator capture folders"
    print(json.dumps(dict(htmlSha256=sha256(html.read_bytes()).hexdigest(),
                          devices=[inspect(path) for path in folders]), indent=2))
