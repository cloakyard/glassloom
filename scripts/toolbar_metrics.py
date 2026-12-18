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


def rim_samples(sizes, gaps, *, outer_only=False):
    """Pixel centers around the nominal 2× circles, relative to the lane center."""
    for index, (offset, diameter) in enumerate(zip(lane(sizes, gaps, 2)[0], sizes)):
        if outer_only and index == 1:
            continue
        y, x = np.mgrid[-diameter-2:diameter+2, -diameter-2:diameter+2]
        depth = (diameter - np.hypot(x + .5, y + .5)) / 2
        mask = (depth >= -1) & (depth < 2)
        if outer_only:
            # The outward semicircles stay circular even when the inward edges merge.
            mask &= (x < 0) if index == 0 else (x >= 0)
        yield y[mask], x[mask] + offset, depth[mask]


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


def _atlas(path, count, dimensions, pixels=None):
    width, height = dimensions
    columns = 10
    rows = (count + columns - 1) // columns
    if pixels is not None:
        tiles = np.zeros((rows * columns, height, width, 3), dtype=np.uint8)
        tiles[:count] = pixels
        sheet = tiles.reshape(rows, columns, height, width, 3).transpose(0, 2, 1, 3, 4)
        Image.fromarray(sheet.reshape(rows * height, columns * width, 3)).save(path, lossless=True)
    with Image.open(path) as im:
        assert im.size == (columns * width, rows * height)
        sheet = np.asarray(im).reshape(rows, height, columns, width, 3)
    frames = sheet.transpose(0, 2, 1, 3, 4).reshape(-1, height, width, 3)[:count]
    if pixels is not None:
        assert np.array_equal(frames, pixels), (path, "lossless atlas round trip")
    return frames


def indexed_recordings(directories, atlas, dimensions):
    """Share exact RGB crops across trials while retaining each timeline's frame order."""
    width, height = dimensions
    unique, indices = {}, {}
    packing = (directories[0]/"frames.bgra").exists()
    for folder in directories:
        raw, index = folder/"frames.bgra", folder/"frame-index.bin"
        assert raw.exists() == packing, (folder, "mixed raw and archived captures")
        if packing:
            ids = []
            for frame in np.fromfile(raw, np.uint8).reshape(-1, height, width, 4):
                key = frame[:, :, 2::-1].tobytes()
                ids.append(unique.setdefault(key, len(unique)))
            assert len(unique) <= 65536
            np.array(ids, dtype="<u2").tofile(index)
        indices[folder] = np.fromfile(index, "<u2")
    count = max(int(ids.max()) for ids in indices.values()) + 1
    pixels = np.frombuffer(b"".join(unique), np.uint8).reshape(count, height, width, 3) if packing else None
    frames = _atlas(atlas, count, dimensions, pixels)
    return frames, indices


def recorded_frames(directory, count, *, compact=False, dimensions=(320, 128)):
    """Pack or read a 2× crop from ControlFrames."""
    width, height = dimensions
    atlas = directory / "frames.webp"
    if compact:
        frames, indices = indexed_recordings([directory], atlas, dimensions)
        assert len(indices[directory]) == count
        return frames[indices[directory]]
    raw = directory / "frames.bgra"
    pixels = None
    if raw.exists():
        pixels = np.fromfile(raw, np.uint8).reshape(count, height, width, 4)[:, :, :, 2::-1]
    return _atlas(atlas, count, dimensions, pixels)


def layer_masks(gap=8):
    y, x = np.ogrid[:168, :400]
    dx, dy = x+.5-200, y+.5-84
    # At 2× each inner circle is 44 + gap pixels from its pair's center.
    # At 32 pt the inner centers cross horizontally. Preserve the sign.
    inner = 72 - (44 + gap)
    dl, dr = np.hypot(dx+inner, dy+16), np.hypot(dx-inner, dy-16)
    crossing = ((abs(dl-44) < 3) & (dr < 40)) | ((abs(dr-44) < 3) & (dl < 40))
    overlap = (dl < 42) & (dr < 42)
    overlap &= (abs(dx) > 5) | (abs(dy) > 5)
    return crossing, overlap


def line_mask():
    _, overlap = layer_masks()
    y, x = np.ogrid[:168, :400]
    # Use the same lens intersection for single and stacked groups. Exclude both
    # symbol centers even when the second pair is absent.
    for side in (-1, 1):
        overlap &= np.hypot(x+.5-200-side*20, y+.5-84-side*16) > 12
    return overlap
