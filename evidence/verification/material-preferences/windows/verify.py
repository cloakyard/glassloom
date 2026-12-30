"""Check a live Windows material replay or its deduplicated lossless archive."""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
import re

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
MODES = ("regular", "protected", "contrast", "solid", "solid-contrast")
STEPS = {"light": "light", "dark": "dark", "pinned-dark": "dark",
         "pinned-return": "dark", "automatic": "light", "system-dark": "dark",
         "system-return": "light", "repinned": "light"}


def references():
    yield "startup", "regular-light"
    for mode in MODES:
        for step, appearance in STEPS.items():
            yield f"{mode}-{step}", f"{mode}-{appearance}"


def recording(source):
    data = json.loads((source / "session.json").read_text())
    states = json.loads((source / "observations.json").read_text())["states"]
    renders = [json.loads(line.split(" ", 2)[2]) for line in (source / "app.log").read_text().splitlines()
               if line.startswith("material state ")]
    return dict(data, observations=states, renders=renders)


def check_profile(mode, light, dark):
    shifted = mode in ("protected", "contrast")
    corners = [[243, 235, 224], [16, 16, 16]] if shifted else [[24, 54, 80], [255, 255, 255]]
    for image in (light, dark):
        assert image[[8, 470], [8, 634]].tolist() == corners, (mode, "backdrop")
    for y in range(8, 480, 96):
        # Exclude the labels and swatches from the plate measurement.
        face = np.s_[y+8:y+72, 250:610]
        assert light[face].mean() - dark[face].mean() > 32, (mode, y, "face")
        for top in (20, 48):
            ink = np.s_[y+top+1:y+top+11, 205:227]
            assert dark[ink].mean() - light[ink].mean() > 32, (mode, y, top, "ink")


def verify(source=None, pack=False):
    data = recording(source) if source else json.loads((HERE / "record.json").read_text())
    assert data["arch"] == "ARM64" and data["windows"].startswith("10.0.")
    assert re.fullmatch("[0-9a-f]{64}", data["binary"])
    assert list(data["png"]) == list(dict(references())), "incomplete replay"
    states = data["observations"]
    assert [s["state"] for s in states] == list(data["png"])
    assert all(s == dict(state=name, window=states[0]["window"], title="Materials",
                         dpi=96, size=[640, 480], windows=1, translation_px=[0, 0])
               for s, name in zip(states, data["png"])) and states[0]["window"]
    # Allow duplicate render callbacks and the intermediate key presses between modes.
    renders = iter(data["renders"])
    for mode in MODES:
        for dark, follow in [(False, False), (True, False), (False, True),
                             (True, True), (False, True), (False, False)]:
            expected = dict(shifted=mode in ("protected", "contrast"), bare=False,
                            dark=dark, opaque=mode.startswith("solid"), contrast="contrast" in mode)
            if follow:
                expected["followSystem"] = True
            if mode != "regular":
                expected["protectText"] = True
            assert expected in renders, (mode, expected)
    frames = {}
    for name, ref in references():
        raw = (source / f"{name}.png" if source else HERE / f"{ref}.png").read_bytes()
        assert sha256(raw).hexdigest() == data["png"][name] == data["png"][ref], (name, ref)
        frames[ref] = raw
    assert len(set(frames.values())) == 10, "collapsed material settings"
    for mode in MODES:
        images = []
        for appearance in ("light", "dark"):
            with Image.open(io.BytesIO(frames[f"{mode}-{appearance}"])) as image:
                assert image.size == (640, 480) and image.mode == "RGB"
                images.append(np.asarray(image))
        check_profile(mode, *images)
    if pack:
        for name, raw in frames.items():
            (HERE / f"{name}.png").write_bytes(raw)
        (HERE / "record.json").write_text(json.dumps(data, indent=1) + "\n")
    print("Windows ARM64 · 41 captures, 10 distinct charts, 50 automatic and 50 pinned plate comparisons passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, help="fresh material_appearance.py output")
    parser.add_argument("--pack", action="store_true", help="replace the archive after verification")
    args = parser.parse_args()
    if not __debug__ or args.pack and not args.capture:
        parser.error("enable assertions and supply --capture when packing")
    verify(args.capture, args.pack)
