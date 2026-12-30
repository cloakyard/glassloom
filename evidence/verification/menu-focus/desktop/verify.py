"""Verify the focused owner after each desktop menu edit."""

import argparse
from pathlib import Path

FOLDER = Path(__file__).resolve().parent
EXPECTED = [
    ("disable-closed", "after"),
    ("disable-open", "after"),
    ("empty-open", "after"),
    ("remove-selection", "menu"),
    ("disable-popup", "before"),
    ("redirect-popup", "after"),
    ("redirect-trigger", "before"),
]


def check(path):
    expected = [f"{event} {target} rendered=true" for event, target in EXPECTED]
    expected.append(f"Passed {len(EXPECTED)} menu focus changes")
    rows = path.read_text(encoding="utf-8-sig").splitlines()
    if rows != expected:
        raise ValueError(f"Unexpected focus state in {path}\n{rows}")
    print(f"All {len(EXPECTED)} changes left focus on the expected rendered control.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, nargs="?")
    path = parser.parse_args().report
    if path is None:
        baseline = (FOLDER / "before.txt").read_text(encoding="utf-8").splitlines()
        before = [
            "disable-closed menu rendered=false",
            "disable-open menu rendered=false",
            "empty-open menu rendered=false",
            "remove-selection menu rendered=true",
            "disable-popup none rendered=false",
            "redirect-popup after rendered=true",
            "redirect-trigger before rendered=true",
            "4 menu focus checks failed",
        ]
        if baseline != before:
            raise ValueError("Unexpected pre-fix focus report")
    check(path or FOLDER / "after.txt")
