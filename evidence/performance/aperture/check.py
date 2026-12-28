"""Compare real view render counts during a 30 fps Aperture replay."""
import argparse
import os
import subprocess
from pathlib import Path

RUNS = [("fixed", "before"), ("fixed", "after"), ("moving", "after"),
        ("moving", "before"), ("fixed", "after"), ("fixed", "before")]


def capture(path, mode, binary, frames):
    env = dict(os.environ, GLASSLOOM_SURF=str(frames.resolve()), GLASSLOOM_SURF_SIZE="1280x720",
               GLASSLOOM_SURF_FPS="30", GLASSLOOM_SURF_MATERIALS="1" if mode == "fixed" else "0")
    out = subprocess.check_output([binary.resolve()], env=env, text=True, timeout=20)
    path.write_text("".join(line for line in out.splitlines(True) if line.startswith("study ")))


def grade(path, moving):
    rows = []
    for line in path.read_text().splitlines():
        label, *values = line.split()
        assert label == "study"
        rows.append(tuple(map(int, values)))
    assert rows[0][0] < 1_000_000 and rows[-1][0] >= 8_000_000
    assert all(a[0] <= b[0] and a[1] <= b[1] for a, b in zip(rows, rows[1:]))
    measured = [row for row in rows if 1_000_000 <= row[0] < 8_000_000]
    assert {r[1] for r in measured} == set(range(31, 241)), path
    counts = [0] * 7
    for us, slot, material, motion, active, scale in measured:
        assert (motion, active, scale) == (moving, 1, 2)
        second = us // 1_000_000 - 1
        assert material == (0 if moving else (0, 0, 1, 1, 2, 2, 0)[second])
        counts[second] += 1
    print(path.name, counts, sum(counts))
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=Path(__file__).parent / "renders")
    parser.add_argument("--capture", nargs=3, type=Path, metavar=("BEFORE", "AFTER", "FRAMES"))
    args = parser.parse_args()
    if args.capture:
        args.folder.mkdir(parents=True, exist_ok=False)
    trials = []
    for i, (mode, build) in enumerate(RUNS):
        path = args.folder / f"{i}-{mode}-{build}.txt"
        if args.capture:
            before, after, frames = args.capture
            capture(path, mode, before if build == "before" else after, frames)
        trials.append(grade(path, mode == "moving"))

    # Both launch orders must save work between transitions without
    # suppressing intermediate spring frames or throttling lens travel.
    for old, new in ((0, 1), (5, 4)):
        for second in (0, 1, 3, 5):
            assert trials[new][second] < trials[old][second] / 2
        for second in (2, 4, 6):
            assert trials[new][second] > trials[new][second - 1]
    assert sum(trials[2]) >= 0.95 * sum(trials[3])
