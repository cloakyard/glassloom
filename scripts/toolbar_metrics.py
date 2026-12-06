"""Matched silhouette and bridge measurements for fixed and moving toolbar groups."""
import numpy as np
from PIL import Image

LAYOUTS = ((44, 44, 44), (36, 60, 44), (60, 36, 52), (52, 40, 64))


def read_rgb(path):
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"), dtype=float)


def specimen(path):
    # The three-button fixture leaves window chrome in the side margins.
    pixels = read_rgb(path)
    center = pixels.shape[1] // 2
    return pixels[:640, center-320:center+320]


def lane(sizes, gap, scale):
    """Centers and edge-gap midpoints relative to the host center, in device pixels."""
    gaps = [gap] * (len(sizes)-1) if np.isscalar(gap) else list(gap)
    assert len(gaps) == len(sizes)-1
    edge = -(sum(sizes) + sum(gaps)) / 2
    centers, joins = [], []
    for index, d in enumerate(sizes):
        centers.append(round((edge + d/2)*scale))
        if index < len(gaps):
            edge += d
            joins.append(round((edge + gaps[index]/2)*scale))
            edge += gaps[index]
    return centers, joins


def face_mask(pixels, bare, cx, cy, left, diameter, scale, width_pt=90):
    # Project the midline color onto the local backdrop-to-face color difference.
    face = np.median(pixels[cy-9*scale:cy-7*scale, left-scale:left+scale], axis=(0, 1))
    delta = face - bare
    assert np.linalg.norm(delta) > 4, (face, bare)
    radius = (diameter // 2 + 2) * scale
    half_width = min(width_pt * scale, cx, pixels.shape[1] - cx)
    area = pixels[cy-radius:cy+radius, cx-half_width:cx+half_width]
    return ((area - bare) @ delta) / np.dot(delta, delta) > .45


def bridge(mask, scale, offset=0):
    return np.count_nonzero(mask[:, mask.shape[1] // 2 + offset]) / scale
