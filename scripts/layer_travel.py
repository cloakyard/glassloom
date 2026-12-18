"""Compare single-command-buffer and staged glass draws throughout the Layers sweep."""
import numpy as np
from PIL import Image

from layer_metrics import ART, check_position, check_shadow
from toolbar_metrics import layer_masks

# Two-point increments put both glyph centers on integral pixels at 2×,
# including the 1.5 pt/step section of the workbench's gap trajectory.
OFFSETS = range(0, 65, 2)
GAPS = np.interp(OFFSETS, [0, 16, 32, 48, 64], [8, -8, 8, 32, 8]).astype(int)
SCENES = ("rocket", "camera", "text")


def check_travel(theme, draw, split, folder):
    results = {}
    for scene in SCENES:
        name = f"page-{theme}" if scene == "text" else scene
        with Image.open(ART/(name+".png")) as image:
            source = image.convert("RGBA")
        paper = np.asarray(source)[:, :, :3]
        pairs = []
        for offset, gap in zip(OFFSETS, GAPS.tolist(), strict=True):
            original, shaded = (draw(source, offset, gap, shadow) for shadow in (0., 1.))
            check_position(original, paper, offset, gap)
            check_position(shaded, paper, offset, gap, shadow=True)
            check_shadow(shaded, original, gap)
            pairs.append(np.stack([original, shaded]))
        for offset, gap, expected in zip(reversed(OFFSETS), reversed(GAPS.tolist()), reversed(pairs), strict=True):
            for shadow, views in enumerate(expected):
                actual = split(source, offset, float(shadow), gap)
                np.testing.assert_array_equal(views, actual, err_msg=f"{theme} {scene} {offset} {gap} {shadow}")

        # Only store the crossing. Keep both orders and the shadow delta
        # lossless. The raw, uncropped views were compared above.
        crops = np.stack(pairs)[:, :, 2:, 12:156, 120:280]
        path = folder/(scene+"-travel.webp")
        save(path, crops)
        observed = load(path)
        np.testing.assert_array_equal(crops, observed)
        results[scene] = measure(observed)
        print(f"{theme} {scene}: {len(pairs)*8} ordered Metal draws matched the staged return", flush=True)
    return results


def save(path, crops):
    base, shaded = crops.transpose(1, 0, 2, 3, 4, 5)
    data = np.stack([base, shaded ^ base])
    sheet = data.transpose(0, 1, 3, 2, 4, 5).reshape(-1, 320, 3)
    Image.fromarray(sheet).save(path, lossless=True)


def load(path):
    with Image.open(path) as sheet:
        assert sheet.mode == "RGB" and sheet.size == (320, 2*len(OFFSETS)*144)
        data = np.asarray(sheet).reshape(2, -1, 144, 2, 160, 3).transpose(0, 1, 3, 2, 4, 5)
    return np.stack([data[0], data[0] ^ data[1]], axis=1)


def measure(crops):
    # The shadow of a rear group may affect the interior of the next one.
    # Exclude the 4 pt mark, even at the narrowest intersection.
    shadow, order, motion = [], [], []
    for i, (gap, frame) in enumerate(zip(GAPS, crops.astype(np.int16), strict=True)):
        crossing, overlap = (m[12:156, 120:280] for m in layer_masks(gap))
        order.append(np.abs(frame[:, 0] - frame[:, 1])[:, crossing])
        if overlap.any():
            shadow.append(np.abs(frame[1] - frame[0])[:, overlap])
        if i:
            motion.append(np.abs(frame - crops[i-1])[:, :, crossing].mean(axis=(2, 3)))
    assert all(delta.mean() > 0 for delta in order), "Paint order lost during the sweep"
    assert np.min(motion) > 0, "Stale frame at the crossing"
    affected = np.concatenate(shadow, axis=1)
    return dict(positions=len(crops), crossing_change=round(float(np.mean(motion)), 3),
                shadow_change=round(float(affected.mean()), 3), shadow_peak=int(affected.max()))
