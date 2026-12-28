"""Regrade the two paired runs of the Rust button CPU fixture."""
from pathlib import Path
from statistics import median


def check(path):
    rows = [line.split() for line in path.read_text().splitlines()]
    if [row[0] for row in rows] != ["false"] * 20 + ["true"] * 20:
        raise ValueError("Expected 20 pairs per input sequence")
    for gesture, trials in (("hold", rows[:20]), ("re-grip", rows[20:])):
        if len({value for _, _, _, old, new in trials for value in (old, new)}) != 1:
            raise ValueError(f"Changed visible samples in {gesture} trial")
        pairs = [(float(old), float(new)) for _, old, new, _, _ in trials]
        if any(not (0 < a < float("inf") and 0 < b < float("inf")) for a, b in pairs):
            raise ValueError("Invalid CPU time")
        before, after = (median(values) for values in zip(*pairs))
        saved = median(1 - b/a for a, b in pairs)
        wins = sum(b < a for a, b in pairs)
        if saved <= 0 or wins <= len(pairs) / 2:
            raise ValueError(f"No repeatable savings on {gesture}")
        print(f"{path.name} {gesture} {before:.2f} → {after:.2f} ns, {saved:.1%} saved, {wins}/20 faster")


if __name__ == "__main__":
    for name in ("first.txt", "second.txt"):
        check(Path(__file__).with_name(name))
