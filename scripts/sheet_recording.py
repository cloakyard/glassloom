"""Lossless storage for the 2× sheet replay crop."""
import hashlib
import json

import numpy as np
from PIL import Image


def frames(path, info, pack):
    """Deduplicate identical frames, retaining every original presentation timestamp."""
    raw = path/"frames.bgra"
    if raw.exists():
        data = np.memmap(raw, np.uint8, "r").reshape(-1, 560, 640, 4)
        unique = {}
        ids = [unique.setdefault(hashlib.sha256(im).digest(), len(unique)) for im in data]
        rgb = data[np.unique(ids, return_index=True)[1], :, :, 2::-1]
        if pack:
            pack.mkdir(parents=True, exist_ok=True)
            for k in range(0, len(rgb), 80):
                group = rgb[k:k+80]
                tiles = np.zeros(((len(group)+7)//8*8, 560, 640, 3), np.uint8)
                tiles[:len(group)] = group
                sheet = tiles.reshape(-1, 8, 560, 640, 3).transpose(0, 2, 1, 3, 4)
                Image.fromarray(sheet.reshape(-1, 5120, 3)).save(
                    pack/f"frames-{k//80}.webp", lossless=True, method=2)
            (pack/"timeline.json").write_text(json.dumps(dict(info, frame_index=ids), indent=2)+"\n")
    else:
        ids = info["frame_index"]
        rgb = np.empty((max(ids)+1, 560, 640, 3), np.uint8)
        for k in range(0, len(rgb), 80):
            with Image.open(path/f"frames-{k//80}.webp") as image:
                sheet = np.asarray(image).reshape(-1, 560, 8, 640, 3)
                tiles = sheet.transpose(0, 2, 1, 3, 4).reshape(-1, 560, 640, 3)
                rgb[k:k+80] = tiles[:len(rgb)-k]
    assert len(ids) == len(info["frames_ms"]) and min(ids) == 0
    return np.array(ids), rgb
