"""Offline sampling diagnostics. The native-grid release test stays in verify-shapes.py."""

import json
import runpy
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
trial = runpy.run_path(str(HERE / "verify.py"))
study, read = trial["study"], trial["read"]


def blocks(a):
    """Group four native samples per 1× pixel without mixing channels."""
    h, w, *tail = a.shape
    return a.reshape(h // 2, 2, w // 2, 2, -1).swapaxes(1, 2).reshape(-1, 4, *tail)


def bands(face):
    erode = study["erode"]
    inner = blocks(erode(face))
    rim = blocks(face) & ~inner
    outside = blocks(~face & ~erode(~face))
    mixed = rim.any(1) & outside.any(1)
    assert (rim | outside)[mixed].all()
    return dict(interior=inner, rim=rim, outside=outside, both=rim | outside,
                mixed=(rim | outside) & mixed[:, None])


def linear_mean(samples):
    encoded = samples / 255
    linear = np.where(encoded <= .04045, encoded / 12.92, ((encoded + .055) / 1.055) ** 2.4)
    mean = linear.mean(axis=1, keepdims=True)
    return 255 * np.where(mean <= .0031308, 12.92 * mean, 1.055 * mean ** (1 / 2.4) - .055)


def rounded(value):
    return round(float(value), 5)


def audit_tile(reference, candidates, masks):
    """Resolve each pose before differencing, retaining native band weights."""
    names = ("static", "positions", "changes")
    totals = {name: {band: np.zeros((3, 3)) for band in masks} for name in candidates}
    previous = {}
    for i, frame in enumerate(reference):
        n = blocks(frame)
        targets = n, n.mean(axis=1, keepdims=True), linear_mean(n)
        for name, images in candidates.items():
            c = blocks(images[i])
            assert np.array_equal(c, np.broadcast_to(c[:, :1], c.shape))
            error = np.stack([c - target for target in targets])
            for band, area in masks.items():
                scores = totals[name][band]
                if i < len(reference) - 1:
                    scores[int(i > 0)] += abs(error[:, area]).mean(axis=(1, 2))
                if i > 1:
                    scores[2] += abs((error[:, area] - previous[name][:, area])).mean(axis=(1, 2))
            previous[name] = error
    return {
        name: {
            band: {key: list(map(rounded, row / (1 if key == "static" else 5)))
                   for key, row in zip(names, scores, strict=True)}
            for band, scores in areas.items()
        }
        for name, areas in totals.items()
    }


def bound(native, current, circular, masks):
    """Oracle bounds on a restricted class of edits, never candidate pixels."""
    n, c, control = map(blocks, (native, current, circular))
    rim, outer, mixed = (masks[k] for k in ("rim", "outside", "mixed"))
    eligible = rim.any(1) & ~masks["interior"].any(1)
    norm = 3 * rim.sum()

    def minimum(allow, objective=rim, preserve_area=False):
        # Any median minimizes absolute error per channel. Projection gives the
        # constrained optimum because this loss is convex and the interval is closed.
        target = np.nanmedian(np.where(objective[allow, :, None], n[allow], np.nan), 1)
        if preserve_area:
            mean = n[allow].mean(1)
            margin = abs(c[allow, 0] - mean)
            target = target.clip(np.ceil(mean - margin), np.floor(mean + margin))
        best = c.copy()
        best[allow] = np.rint(target[:, None]).astype(c.dtype)
        # For objective = R + O, subtract the current outer sum. This is a lower
        # bound on R only when O_new <= O_current.
        return rounded((abs(best - n)[objective].sum() - abs(c - n)[objective & ~rim].sum()) / norm)

    split = {}
    for key, samples in (("mixed", rim & mixed), ("remaining", rim & ~mixed)):
        a, b = abs(c - n)[samples], abs(control - n)[samples]
        split[key] = dict(samples=int(samples.sum()), continuous=rounded(a.mean()),
                          circular=rounded(b.mean()), contribution=rounded((a - b).sum() / norm))
    return dict(
        mixedPixels=int(mixed.any(1).sum()), inner=split,
        fullRimOnly=minimum(rim.all(1)),
        excludeMixed=minimum(rim.any(1) & ~outer.any(1)),
        preserveInteriorAndArea=minimum(eligible, preserve_area=True),
        preserveInteriorAndOuterSum=minimum(eligible, rim | outer),
        preserveInteriorAndOuterSumAtLeastHalfCovered=minimum(eligible & (rim.sum(1) >= 2), rim | outer),
    )


def load(folder, scale, circular=False):
    prefix = "control" if circular else "shift"
    static = "circular" if circular else "curves"
    frames = [read(folder / f"{static}.png", scale)]
    for i, dx in enumerate(study["OFFSETS"]):
        image = read(folder / f"{prefix}-{i}.png", scale)
        study["check_backdrop"](image, dx)
        frames.append(image)
    drift = abs(frames[1][8:692] - frames[-1][8:692])
    if scale == 2:
        assert drift.max() <= 4 and drift.mean() < .01
    else:
        assert not drift.any()
    return np.stack(frames)


def grade():
    assert len(study["OFFSETS"]) == 6
    result = {"columns": ["native", "area_sRGB", "area_linear_light"]}
    for theme in ("dark", "light"):
        folder = study["REFERENCE"] / theme / "swiftui"
        windows = HERE.parent / "windows-arm" / f"shapes-{theme}"
        reference = load(folder, 2)
        mask = read(folder / "mask.png", 2)[:, :, 0] > 127
        images = dict(continuous=load(windows, 1), circular=load(windows, 1, True))
        tiles = result[theme] = {}
        for row, y in (("panel", 64), ("compact", 172)):
            for color, x in (("gray", 100), ("plum", 260), ("amber", 420)):
                tile = np.s_[2*y-96:2*y+96, 2*x-148:2*x+148]
                masks = bands(mask[tile])
                frames = (slice(None), *tile)
                native = reference[frames]
                cases = {k: v[frames] for k, v in images.items()}
                scores = tiles[f"{row}_{color}"] = audit_tile(native, cases, masks)
                if (theme, row, color) == ("dark", "compact", "gray"):
                    current = cases["continuous"]
                    result["constraints"] = bound(native[0], current[0], cases["circular"][0], masks)
                    # One whole pixel of misregistration must remain detectable in all views.
                    shifted = audit_tile(native, {"shifted": np.roll(current, 2, axis=2)}, masks)
                    for metric in ("static", "positions", "changes"):
                        a = scores["continuous"]["both"][metric]
                        b = shifted["shifted"]["both"][metric]
                        assert all(x < y for x, y in zip(a, b, strict=True))
                    web = dict(zip(trial["MODES"], trial["captures"](HERE), strict=True))
                    result["trials"] = audit_tile(native, {k: v[frames] for k, v in web.items()}, masks)
                    del web
    return result


if __name__ == "__main__":
    data = grade()
    assert data == json.loads((HERE / "sampling.json").read_text())
    print("Verified coarse-grid bounds, 12 Windows tiles and two WebGPU experiments.")
