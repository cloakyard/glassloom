"""Bound the changes needed on the archived dark compact lens. No renderer input or output."""
import json
import runpy
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sampling = runpy.run_path(str(HERE / "sampling.py"))
read, blocks, load = (sampling[k] for k in ("read", "blocks", "load"))
COLORS = ("gray", "plum", "amber")


def board():
    reference = sampling["study"]["REFERENCE"] / "dark/swiftui"
    windows = HERE.parent / "windows-arm/shapes-dark"
    native, current = load(reference, 2), load(windows, 1)
    control = read(windows / "circular.png", 1)
    mask = read(reference / "mask.png", 2)[:, :, 0] > 127
    areas, errors, pixels = [], [], []
    for x in (100, 260, 420):
        tile = np.s_[248:440, 2*x-148:2*x+148]
        areas.append(sampling["bands"](mask[tile]))
        support = np.stack([blocks(frame[tile]) for frame in current])
        assert np.all(support == support[:, :, :1])
        pixels.append(support[:, :, 0])
        errors.append(support - np.stack([blocks(frame[tile]) for frame in native]))
        if x == 100:
            circular = blocks(control[tile] - native[0][tile])
    for region in areas[0]:
        assert all(np.array_equal(a[region], areas[0][region]) for a in areas[1:])
    return areas[0], np.stack(errors), np.stack(pixels), circular


def shared(error, rim, mixed):
    # Each Windows pixel is one RGB value facing four SwiftUI targets.
    # Either middle value minimizes absolute error, independently per channel.
    groups = []
    for count in (1, 2, 3):
        select = mixed & (rim.sum(1) == count)
        delta = error[select]
        low, high = np.sort(delta, axis=1)[:, 1:3].transpose(1, 0, 2)
        best = np.abs(delta - low[:, None]).sum()
        if count == 2:
            assert (low <= 0).all() and (high >= 0).all()
        groups.append(dict(innerSamples=count, pixels=int(select.sum()),
                           current=int(abs(delta).sum()), minimum=int(best)))
    return groups


def search(bank, valid, budget):
    """Find one feasible integer assignment. The lower bounds do not depend on convergence."""
    rows = np.arange(len(bank))
    weights = np.zeros(len(budget), dtype=np.int64)
    # Use integer weights and deterministic tie breaking throughout.
    weights[0] = 1_000_000
    best = -np.inf
    # Seed with a weighted sum, increasing penalties on violated constraints.
    for _ in range(256):
        choice = np.where(valid, bank @ weights, 10**12).argmin(1)
        total = bank[rows, choice].sum(0)
        if weights @ total > best:
            best, seed = weights @ total, choice
        weights[1:] = np.maximum(0, weights[1:] + total[1:])
    # Change one mirrored pair at a time, reducing squared violations.
    choice = seed
    total = bank[rows, choice].sum(0)
    while (total > budget).any():
        options = total + bank - bank[rows, choice][:, None]
        costs = (np.maximum(0, options - budget) ** 2).sum(-1)
        i, j = np.unravel_index(np.where(valid, costs, 10**12).argmin(), valid.shape)
        assert costs[i, j] < costs[i, choice[i]], "no feasible witness found"
        choice[i], total = j, options[i, j]
    return choice


def witness(masks, errors, pixels, required):
    """Use all reference frames to establish feasibility, never a shipping lookup table."""
    # Mirror left/right, use a single neutral integer offset on all three backgrounds,
    # freeze pixels touching the interior, and keep the renderer's one-point padding.
    rim, outer = masks["rim"], masks["outside"]
    y, x = np.indices((96, 148))
    area = (abs(x + .5 - 74) < 39) & (abs(y + .5 - 48) < 37)
    eligible = masks["both"].any(1) & ~masks["interior"].any(1) & area.ravel()
    pairs = np.arange(96*148).reshape(96, 148)
    pairs = np.stack([pairs, pairs[:, ::-1]], -1)[eligible.reshape(x.shape) & (x >= 74)]
    assert eligible[pairs].all() and pairs.size == eligible.sum()
    offsets = np.arange(-3, 4)
    floor = pixels[:, :, pairs].min(axis=(0, 1, 3, 4))
    ceiling = pixels[:, :, pairs].max(axis=(0, 1, 3, 4))
    valid = (floor[:, None] + offsets >= 0) & (ceiling[:, None] + offsets <= 255)

    # Rows are mirrored pairs, columns are allowed offsets. Each choice has 36
    # costs, one for each of two bands at six poses on three backgrounds.
    costs = []
    for frame in errors[:, :-1].reshape(-1, *errors.shape[2:]):
        e = frame[pairs]
        change = abs(e[..., None] + offsets) - abs(e[..., None])
        for band in (rim, outer):
            costs.append((change * band[pairs, :, None, None]).sum(axis=(1, 2, 3)))
    budget = np.zeros(len(costs), dtype=np.int64)
    budget[0] = -required
    choices = search(np.stack(costs, -1), valid, budget)
    adjustment = np.zeros(len(rim), dtype=np.int16)
    adjustment[pairs] = offsets[choices, None]
    assert not adjustment[~eligible].any()
    proposed = pixels + adjustment[:, None]
    assert proposed.min() >= 0 and proposed.max() <= 255
    assert np.array_equal(np.diff(proposed[:, 1:], axis=1), np.diff(pixels[:, 1:], axis=1))
    change = abs(errors + adjustment[:, None, None]) - abs(errors)
    by_band = np.stack([change[:, :-1, band].sum((-1, -2)) for band in (rim, outer)], -1)
    assert (by_band.ravel() <= budget).all() and (by_band < 0).all()
    scores = {name: values.tolist() for name, values in zip(COLORS, by_band, strict=True)}
    mixed = masks["mixed"].any(1)
    support = {}
    for name, region in (("mixed", mixed), ("otherRim", rim.any(1) & ~mixed),
                         ("otherOutside", outer.any(1) & ~mixed)):
        support[name] = dict(changed=int(np.count_nonzero(adjustment[region])),
                             inner=int(change[0, 0][rim & region[:, None]].sum()),
                             outside=int(change[0, 0][outer & region[:, None]].sum()))
    return scores, support


def grade():
    masks, errors, pixels, circular = board()
    rim = masks["rim"]
    error = errors[0, 0]
    control, current = int(abs(circular[rim]).sum()), int(abs(error[rim]).sum())
    groups = shared(error, rim, masks["mixed"].any(1))
    available = sum(row["current"] - row["minimum"] for row in groups)
    # Even with unrestricted support and no exterior constraint, ±2 cannot pass.
    # Project an integer median onto the interval of permitted changes.
    active = rim.any(1)
    samples = np.where(rim[active, :, None], error[active], np.nan)
    best = np.rint(np.nanmedian(samples, axis=1)).clip(-2, 2)
    capped = int(np.nansum(abs(samples - best[:, None])))
    assert current - available > control and capped > control
    scores, support = witness(masks, errors, pixels, current - control + 1)
    channels = int(3*rim.sum())
    assert round((current + scores["gray"][0][0]) / channels, 3) < round(control / channels, 3)
    return dict(innerChannels=channels, circular=control, current=current,
                mixed=groups, mixedOnlyFloor=current-available, twoCodeFloor=capped,
                threeCodeSupport=support, threeCodeDeltas=scores)


if __name__ == "__main__":
    assert grade() == json.loads((HERE / "rim_budget.json").read_text())
    print("Verified mixed-pixel and two-code limits, 36 band comparisons and 15 unchanged shifts.")
