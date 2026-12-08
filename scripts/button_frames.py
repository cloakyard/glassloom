"""Common capture indexing and ring measurements for the ten-button grid."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

STOPS = ["Mini Route", "Mini Soundings", "Small Route", "Small Soundings",
         "Route", "Soundings", "Large Route", "Large Soundings", "Extra Large Route",
         "Extra Large Soundings"]


def read(path):
    return json.loads((path/"focus.json").read_text())


def frames(path, names, *, first="open"):
    # Keep an index of lossless RGB frames, including repeated settled states.
    index = path/"frames.json"
    if (path/(first+".png")).exists():
        unique = {}
        ids = []
        for name in names:
            with Image.open(path/(name+".png")) as raw:
                im = raw.convert("RGB")
                key = im.tobytes()
                if key not in unique:
                    unique[key] = len(unique)
                    im.save(path/f"frame-{unique[key]}.png")
                ids.append(unique[key])
        index.write_text(json.dumps(ids)+"\n")
    ids = json.loads(index.read_text())
    assert len(ids) == len(names)
    images = {}
    for name, i in zip(names, ids):
        with Image.open(path/f"frame-{i}.png") as im:
            images[name] = np.asarray(im.convert("RGB"))
    return images


def ring(frame, scale):
    # Two strips through the external ring, clear of the face and glyphs.
    background = frame[60*scale, 180*scale].astype(float)
    hits = []
    for i in range(10):
        x = (90+180*(i%2))*scale
        y = (46+62*(i//2))*scale
        h = (13, 20, 24, 28, 36)[i//2]
        # At 1× the 13 pt Mini face starts half a point above the nominal
        # center. Round its top down and sample two pixels beyond the face.
        top = y - (h*scale+1)//2
        bands = frame[[top-2*scale, top+h*scale+2*scale-1], x-6*scale:x+6*scale]
        if np.all(abs(bands-background).mean(axis=(1, 2)) > 12):
            hits.append(i)
    return hits


def board(path, pairs, rows):
    # Preserve the original 2× face pixels. Omit the gap between columns.
    page = Image.new("RGB", (800, 752), "#faf9f6")
    pen = ImageDraw.Draw(page)
    font = ImageFont.load_default(size=24)
    for x, title in ((198, "SwiftUI"), (602, "GPUI")):
        pen.text((x, 25), title, anchor="mm", font=font, fill="#202321")
    for row, (mode, name, index, label) in enumerate(rows):
        y = 48 + row*140
        pen.text((400, y+23), label, anchor="mm", font=font, fill="#202321")
        for col, images in enumerate(pairs[mode]):
            center = 92 + 124*index
            frame = images[name][center-46:center+46]
            strip = np.concatenate([frame[:, 94:266], frame[:, 428:652]], axis=1)
            page.paste(Image.fromarray(strip), (404*col, y+46))
    page.save(path)


def verify(root, paired, mac_run, rows):
    result = {}
    for theme in ("light", "dark"):
        if paired:
            modes, pairs = {}, {}
            for mode in ("off", "on"):
                modes[mode], pairs[mode] = mac_run(root/mode, theme, mode == "on")
            assert modes["off"]["os"] == modes["on"]["os"]
            result[theme] = modes
            board(root/(theme+".png"), pairs, rows)
        else:
            enabled = read(root/theme/"swiftui")["keyboardNavigation"]
            result[theme], _ = mac_run(root, theme, enabled)
    if not paired:
        assert result["light"]["keyboard_navigation"] == result["dark"]["keyboard_navigation"]
    return result


def run(description, mac_run, linux_run, rows):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("root", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--paired", action="store_true")
    mode.add_argument("--linux", choices=("light", "dark"))
    args = parser.parse_args()
    results = linux_run(args.root, args.linux) if args.linux else verify(args.root, args.paired, mac_run, rows)
    (args.root/"results.json").write_text(json.dumps(results, indent=2)+"\n")
    print("Button grid checks passed", args.root)
