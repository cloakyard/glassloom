"""Check spatial limits on a fixed neutral correction, without fitting a renderer."""
import argparse
import json
import runpy
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
board = runpy.run_path(str(HERE.parent / "rim_budget.py"))["board"]


def neighbors(masks):
    y, x = np.indices((96, 148))
    pad = (abs(x + .5 - 74) < 39) & (abs(y + .5 - 48) < 37)
    region = masks["both"].any(1) & ~masks["interior"].any(1) & pad.ravel()
    pixels = np.flatnonzero(region)
    # Collapse the frozen pixels into a single node with value zero.
    nodes = np.full(region.size, len(pixels))
    nodes[pixels] = np.arange(len(pixels))
    grid = nodes.reshape(pad.shape)
    horizontal = np.stack((grid[:, :-1], grid[:, 1:]), axis=-1)
    vertical = np.stack((grid[:-1], grid[1:]), axis=-1)
    links = np.concatenate((horizontal.reshape(-1, 2), vertical.reshape(-1, 2)))
    links = np.unique(np.sort(links[links[:, 0] != links[:, 1]], axis=1), axis=0)
    # Every editable point can reach the frozen exterior or interior in three hops.
    reached = np.arange(len(pixels) + 1) == len(pixels)
    counts = []
    for _ in range(3):
        reached[links[reached[links].any(1)]] = True
        counts.append(int(reached.sum() - 1))
    assert counts == [424, 780, 816] and reached.all()
    return pixels, links


def costs(data, pixels, limit):
    masks, errors, colors, _ = data
    offsets = np.arange(-limit, limit + 1, dtype=np.int64)
    low = colors[:, :, pixels].min(axis=(0, 1, 3))
    high = colors[:, :, pixels].max(axis=(0, 1, 3))
    valid = (low[:, None] + offsets >= 0) & (high[:, None] + offsets <= 255)
    # Three lenses, static followed by five shifted positions. The final
    # duplicate in the archive still participates in the no-clipping check.
    scores = []
    for lens in errors:
        for frame in lens[:-1]:
            e = frame[pixels]
            change = abs(e[..., None] + offsets) - abs(e[..., None])
            for name in ("rim", "outside"):
                scores.append((change * masks[name][pixels, :, None, None]).sum((1, 2)))
    return offsets, valid, np.stack(scores, -1)


def upper_bound(data, pixels, links, limit, jump, denominator):
    # An exact integer certificate. Add nonpositive weighted constraints to
    # the inner change. Each pixel's best independent choice then gives a
    # lower bound on that change, i.e. an upper bound on recoverable error.
    offsets, valid, scores = costs(data, pixels, limit)
    # Two exterior penalties suffice. Columns 11 and 13 are the final
    # distinct gray position (+40) and the static plum exterior.
    objective = denominator * scores[:, :, 0] + scores[:, :, 11] + 3 * scores[:, :, 13]
    entries = json.loads((HERE / "weights.json").read_text())[str(jump)]
    # Signed edge weights choose which directed inequality to include.
    coefficient = np.zeros(len(pixels) + 1, np.int64)
    penalty = 0
    for edge, weight in entries:
        i, j = links[edge]
        coefficient[i] += weight
        coefficient[j] -= weight
        penalty += jump * abs(weight)
    objective += coefficient[:-1, None] * offsets
    assert valid[:, limit].all()  # A zero offset is always available.
    minimum = np.where(valid, objective, np.iinfo(np.int64).max).min(1).sum()
    return int(penalty - minimum) // denominator


def witness(data, pixels, links, limit, jump):
    # Optional independent construction. Relax each offset to a distribution,
    # then round and recheck every condition in integers on the original images.
    from scipy.optimize import linprog
    from scipy.sparse import csr_matrix, vstack

    offsets, valid, scores = costs(data, pixels, limit)
    rows, cols = np.nonzero(valid)
    points = csr_matrix((np.ones(len(rows)), (rows, np.arange(len(rows)))),
                        shape=(len(pixels) + 1, len(rows)))
    levels = points.multiply(offsets[cols]).tocsr()
    edges = levels[links[:, 0]] - levels[links[:, 1]]
    changes = scores[valid]
    result = linprog(changes[:, 0], A_ub=vstack([csr_matrix(changes[:, 1:].T), edges, -edges]),
                     b_ub=np.r_[np.full(35, -8), np.full(2 * len(links), jump)],
                     A_eq=points[:-1], b_eq=np.ones(len(pixels)), method="highs")
    assert result.success
    shift = np.rint(levels @ result.x).astype(np.int64)
    assert shift[-1] == 0 and abs(shift).max() <= limit
    assert abs(shift[links[:, 0]] - shift[links[:, 1]]).max() <= jump
    masks, errors, colors, circular = data
    correction = np.zeros(len(masks["rim"]), dtype=np.int64)
    correction[pixels] = shift[:-1]
    adjusted = colors + correction[:, None]
    assert adjusted.min() >= 0 and adjusted.max() <= 255
    assert np.array_equal(np.diff(adjusted[:, 1:], axis=1), np.diff(colors[:, 1:], axis=1))
    amended = errors + correction[:, None, None]
    change = abs(amended) - abs(errors)
    for name in ("rim", "outside"):
        assert (change[:, :-1, masks[name]].sum((-1, -2)) < 0).all()
    rim = masks["rim"]
    total = int(abs(amended[0, 0][rim]).sum())
    assert total < abs(circular[rim]).sum()
    print(f"±{limit} with jump {jump} reached {total} across 36 improving bands and 15 identical changes.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--solve", action="store_true", help="also construct feasible solutions using SciPy")
    args = parser.parse_args()
    data = board()
    masks, errors, _, circular = data
    pixels, links = neighbors(masks)
    rim = masks["rim"]
    needed = int(abs(errors[0, 0][rim]).sum() - abs(circular[rim]).sum() + 1)
    assert needed == 3207
    # A jump of three bounds every offset by nine via the three-hop path.
    for limit, jump, denominator, expected in ((9, 3, 6, 3116), (3, 4, 8, 3183)):
        maximum = upper_bound(data, pixels, links, limit, jump, denominator)
        assert maximum == expected < needed
        print(f"±{limit} with jump {jump} can recover at most {maximum} of {needed} required units.")
    if args.solve:
        witness(data, pixels, links, 4, 4)
        witness(data, pixels, links, 3, 5)
