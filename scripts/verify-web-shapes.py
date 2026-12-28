#!/usr/bin/env python3
"""Compare the isolated browser tile and full nine-lens board with SwiftUI."""
import json
import runpy
import sys
from pathlib import Path

import numpy as np
from PIL import Image

study = runpy.run_path(str(Path(__file__).with_name("verify-shapes.py")))
read, erode, offsets = (study[k] for k in ("read", "erode", "OFFSETS"))
compact = np.s_[248:440, 688:992]  # SwiftUI compact lens on the blue and cream backdrop, x 420, y 172


def lighting(board, reference, mask, scale):
    """Measure all nine rims together and the compact blue/cream rim separately."""
    native = read(reference/"shift-2.png", 2)
    rim = mask & ~erode(mask)
    baseline = read(board/"shift-2.png", scale)
    assert np.array_equal(baseline, read(board/"reset.png", scale)), (board, "lighting reset")

    def sample(image):
        delta = abs(image-native)
        return {"all": round(float(delta[rim].mean()), 3),
                "compactBlue": round(float(delta[compact][rim[compact]].mean()), 3)}

    scores = {"default": sample(baseline)}
    for name in ("rim", "highlight", "halo"):
        for value in (50, 150):
            key = f"{name}-{value}"
            frame = read(board/(key+".png"), scale)
            study["check_backdrop"](frame, 0)
            assert not np.array_equal(frame[rim], baseline[rim]), (board, key)
            scores[key] = sample(frame)
    return scores


def isolated(path, theme, scale, mode, tile):
    reference = study["REFERENCE"]/theme/"swiftui"
    mask = read(reference/"mask.png", 2)[compact][:, :, 0] > 127
    result = {}
    for state in ("wide", "tall", "restored", "compact"):
        if state == "compact":
            face = mask
        else:
            native, face = study["tiles"](read(reference/(state+".png"), 2), theme, state)["default"]
        image = tile(state)
        assert np.array_equal(image[0, 0], [31, 92, 117]), (path, image[0, 0])
        # Compare silhouettes independently of tint. A solid fill is allowed to
        # be darker than the backdrop, unlike the translucent SwiftUI reference.
        distance = abs(image-image[0, 0]).max(axis=2)
        assert distance[96, 152] >= 8, (path, state, distance[96, 152])
        actual = distance > distance[96, 152]*.5
        iou = float((actual & face).sum() / (actual | face).sum())
        assert iou > .96, (path, state, iou)
        sample = {"iou": round(iou, 5)}
        if mode != "opaque" and state != "compact":
            inside = erode(face)
            error = abs(image-native)
            sample.update(interior=round(float(error[inside].mean()), 3),
                          rim=round(float(error[face & ~inside].mean()), 3))
            assert sample["interior"] < 8 and sample["rim"] < 16, (path, state, sample)
        result[state] = sample
    assert np.array_equal(tile("wide"), tile("restored")), path
    return result


def read_tile(path, scale):
    with Image.open(path) as im:
        assert im.size == (152*scale, 96*scale), (path, im.size)
        data = np.asarray(im.convert("RGB"), dtype=np.int16)
    return data if scale == 2 else data.repeat(2, axis=0).repeat(2, axis=1)


def compare(path):
    mode, theme, scale, _ = path.stem.split("-")
    scale = int(scale)
    reference = study["REFERENCE"]/theme/"swiftui"

    def tile(state):
        return read_tile(path.with_name(path.name.replace("wide", state)), scale)

    result = isolated(path, theme, scale, mode, tile)
    if mode == "opaque":
        return result
    board_mask = read(reference/"mask.png", 2)[:, :, 0] > 127
    mask = board_mask[compact]
    inside = erode(mask)
    board = path.with_name(path.stem.removesuffix("-wide"))
    # Reuse the desktop checks for backdrop registration, return to the
    # starting frame, the stationary row and the six moving lens responses.
    result["board"] = study["shift_errors"](reference, board, board_mask, scale, False)
    result["lighting"] = lighting(board, reference, board_mask, scale)
    assert np.array_equal(tile("return"), tile("shift-0")), (path, "resize return")
    for kind in ("shift", "control"):
        errors, changes, full = [], [], []
        for i, dx in enumerate(offsets):
            image = tile(f"{kind}-{i}")
            native = read(reference/f"shift-{i}.png", 2)[compact]
            boundary = 152 + dx*2
            assert (image[0, :boundary] == [31, 92, 117]).all()
            assert (image[0, boundary:] == [233, 223, 207]).all()
            if i:
                actual = (image-prev)[inside]
                expected = (native-prev_ref)[inside]
                assert actual.mean(axis=0) @ expected.mean(axis=0) > 0, (path, kind, i)
                changes.append(abs(actual-expected).mean())
            if i < len(offsets)-1:
                bands = (inside, mask & ~inside)
                errors.append([abs(image-native)[band].mean() for band in bands])
                same_lens = read(board/f"{kind}-{i}.png", scale)[compact]
                full.append([abs(same_lens-native)[band].mean() for band in bands])
            prev, prev_ref = image, native
        assert np.array_equal(image, tile(kind+"-0")), (path, kind, "return")
        result[kind] = dict(interior=round(float(np.mean(errors, axis=0)[0]), 3),
                            rim=round(float(np.mean(errors, axis=0)[1]), 3),
                            change=round(float(np.mean(changes)), 3))
        score = result[kind]
        score["onBoard"] = dict(zip(("interior", "rim"), np.mean(full, axis=0).round(3).tolist()))
        for key in ("interior", "rim"):
            assert abs(score[key]-score["onBoard"][key]) < .2, (path, kind, score)
        assert score["interior"] < 10 and score["rim"] < 19 and score["change"] < 10, (path, kind, score)
    # Changing the shape must alter the actual pixels, including with WebGL 2.
    assert not np.array_equal(tile("shift-2"), tile("control-2")), path
    return result


if __name__ == "__main__":
    print(json.dumps({p.stem[:-5]: compare(p) for p in sorted(Path(sys.argv[1]).glob("*-wide.png"))}))
