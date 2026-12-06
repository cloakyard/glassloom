"""Common capture indexing and ring measurements for the ten-button grid."""
import json

import numpy as np
from PIL import Image

STOPS = ["Mini Route", "Mini Soundings", "Small Route", "Small Soundings",
         "Route", "Soundings", "Large Route", "Large Soundings", "Extra Large Route",
         "Extra Large Soundings"]


def read(path):
    return json.loads((path/"focus.json").read_text())


def frames(path, names):
    # Keep an index of lossless RGB frames, including repeated settled states.
    index = path/"frames.json"
    if (path/"open.png").exists():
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
