"""Matched silhouette and bridge measurements for fixed and moving toolbar pairs."""
import numpy as np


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
