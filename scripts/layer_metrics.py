"""Registration, color and order checks shared by window captures and shader replays."""
import csv
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms

from toolbar_metrics import layer_masks

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "reference/groups"
VIEWS = ("left", "right", "left-right", "right-left")
MARK = [51, 204, 153]


def field_frames(theme, app):
    """Convert original display bytes into sRGB for the workbench."""
    path = ROOT / "evidence/interaction/field" / theme / app / "frames.webp"
    names = [c["name"] for c in csv.DictReader((ART/"field.csv").read_text().splitlines())]
    with Image.open(path) as sheet:
        display = ImageCms.ImageCmsProfile(BytesIO(sheet.info["icc_profile"]))
        srgb = ImageCms.profileToProfile(sheet, display, ImageCms.createProfile("sRGB"))
        return dict(zip(names, np.asarray(srgb).reshape(-1, 168, 400, 3), strict=True))


def mae(delta):
    return round(float(np.abs(delta).mean()), 3)


def backdrop(artwork, shift):
    # Original Mac probe center in device pixels, adjusted for odd-sized photos.
    h, w = artwork.shape[:2]
    x = 120 - 2*int(np.floor(160-w/4))
    y = 316 - 2*int(np.floor(232-h/4)) + 2*shift
    return artwork[y:y+168, x:x+400]


def check_position(tiles, artwork, shift, gap, *, bare=None, shadow=False):
    paper = backdrop(artwork, shift)
    if bare is not None:
        # The Mac display transform can round colors. Compare to the captured
        # bare control after checking its registration against the source PNG.
        if np.max(abs(bare[80:88, 196:204] - MARK)) > 2:
            raise ValueError("Missing registration mark on the bare control")
        if mae(bare.astype(float) - paper) > 1:
            raise ValueError(f"Bare artwork does not match shift {shift}")
        paper = bare
    tolerance = 2 if bare is not None else 0
    if np.max(abs(tiles[:, 80:88, 196:204] - MARK)) > tolerance:
        raise ValueError("The last opaque sibling changed")
    # The SwiftUI shadow extends into the bottom band. Keep the complete top
    # strip and the bottom left corner clear even at the widest pair.
    width = 12 if bare is not None or shadow else paper.shape[1]
    if not np.all(tiles[:, :12] == paper[:12]) or not np.all(tiles[:, -12:, :width] == paper[-12:, :width]):
        raise ValueError(f"Uncovered artwork does not match shift {shift}")
    for k, side in enumerate((-1, 1)):
        cy, cx = 84 + side*16, 200 + side*72
        # Both glyphs in the isolated group and both outer glyphs in the
        # stacked views stay in front. Inner glyphs can be refracted there.
        for sign in (-1, 1):
            mid = cx + sign*(44 + gap)
            views = [k, 2, 3] if side == sign else [k]
            if not np.all(tiles[views, cy-4:cy+4, mid-8:mid+8] == 255):
                raise ValueError(f"Wrong button centers for gap {gap}")
        opposite = slice(320, 368) if side == -1 else slice(32, 80)
        if not np.array_equal(tiles[k, :, opposite], paper[:, opposite]):
            raise ValueError("Unexpected second group in isolated control")
    if np.array_equal(tiles[2], tiles[3]):
        raise ValueError("Both paint orders produced the same pixels")


def scores(live, native, gap=8):
    crossing, overlap = layer_masks(gap)
    y, x = np.ogrid[:168, :400]
    # Isolate the two circles, excluding the labels and the bridge.
    faces = []
    for side in (-1, 1):
        r = np.hypot(abs(x+.5-200-side*72)-(44 + gap), y+.5-84-side*16)
        faces.append((r > 12) & (r < 40))
    a, b = native.astype(float), live.astype(float)
    diff = b-a
    rim, expected = ((f[2]-f[3])[crossing].ravel() for f in (b, a))
    if mae(rim-expected) >= mae(rim+expected):
        raise ValueError("Reversed or missing paint order at the crossing")
    return dict(single=mae(np.concatenate([diff[i][face] for i, face in enumerate(faces)])),
                overlap=mae(diff[2:, overlap]),
                right_front=mae(diff[2][overlap]), left_front=mae(diff[3][overlap]),
                crossing=mae(diff[2:, crossing]), order_error=mae(rim-expected),
                order_correlation=round(float(np.corrcoef(rim, expected)[0, 1]), 3))


def check_shadow(views, original, gap):
    """An isolated group may only darken in the lower exterior of its contour."""
    y, x = np.ogrid[:168, :400]
    for index, side in enumerate((-1, 1)):
        dx = abs(x + .5 - 200 - side * 72) - (44 + gap)
        dy = y + .5 - 84 - side * 16
        radius = np.hypot(dx, dy)
        # The inward arcs may merge into a bridge. Bound the reach there by
        # the bottom of the pair rather than the individual circle radii.
        outside = (dy > 0) & (dy < 64) & (radius >= 44) & ((dx < 0) | (radius < 64))
        delta = views[index].astype(int) - original[index]
        if np.any(delta[~outside]) or delta.min() < -4 or delta.max() > 0 or not np.any(delta):
            raise ValueError("Expected a soft shadow below each isolated group")


def shadow_error(live, native, gap):
    """Compare changes from the bare control on the outward lower arcs at 2×."""
    y, x = np.ogrid[:168, :400]
    dx, dy = abs(x + .5 - 272) - (44 + gap), y + .5 - 100
    radius = np.hypot(dx, dy)
    # Exclude the bridge, the inner face and the first point of edge coverage.
    mask = (dx > 0) & (dy > 0) & (radius >= 46) & (radius < 64)
    def delta(tiles):
        return tiles[2][mask].astype(float) - tiles[0][mask]
    return mae(delta(live) - delta(native))
